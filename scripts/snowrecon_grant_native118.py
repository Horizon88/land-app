"""TNM metadata, with separate validity and native source gates."""

from snowrecon_grant118 import D, W, read, save, start, close, df
from shapely.ops import transform
import shapely as sh
import requests
from pyproj import Transformer
import json, sys


def fetch(url, params=None, span=None):
    for trial in range(2):
        p = D / "disk.json"
        log = read(p)
        limit = span[1] - span[0] + 1 if span else 1000000
        if sum(x["bytes"] for x in log["requests"]) + limit > int(0.3 * 2**30):
            raise RuntimeError("meter")
        guard = df()
        if guard["free"] < (7 if span else 6) * 2**30:
            raise RuntimeError("queued_disk")
        item = dict(
            guard, kind="native range" if span else "TNM metadata", url=url, bytes=0
        )
        log["requests"].append(item)
        if span:
            item["span"] = span
        try:
            with requests.get(
                url,
                params=params,
                headers={"Range": "bytes=%s-%s" % span} if span else {},
                stream=True,
                allow_redirects=False,
                timeout=45,
            ) as res:
                item["status"] = res.status_code
                if res.status_code == 504 and trial == 0:
                    continue
                if res.status_code != (206 if span else 200):
                    raise RuntimeError(res.status_code)
                data = res.raw.read(limit, decode_content=True)
                item["bytes"] = len(data)
                if span:
                    assert (
                        res.headers["Content-Range"].startswith("bytes %s-%s/" % span)
                        and len(data) == limit
                    )
                    return res.headers, data
                return json.loads(data)
        except requests.Timeout:
            item["status"] = "timeout"
            if trial:
                raise
        finally:
            save(p, log)


def geom(keys):
    land = read(D / "land.json")
    return sh.union_all([sh.from_wkb(land[k]["shape"]) for k in keys])


def catalog():
    start()
    out = []
    for row in [x for x in read(D / "layouts.json") if x["status"] == "TNM queue"][:10]:
        assert row["fit"]["status"] == "qualified"
        bbox = transform(
            Transformer.from_crs(5070, 4326, always_xy=True).transform,
            geom(row["lots"]).buffer(500),
        ).bounds
        d = fetch(
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            dict(
                bbox=",".join(map(str, bbox)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        )
        assert len(d["items"]) == d["total"]
        products = [
            dict(
                url=x["downloadURL"],
                valid=x.get("validCellCount"),
                bounds=x["boundingBox"],
            )
            for x in d["items"]
        ]
        out.append(dict(lots=row["lots"], bbox=bbox, products=products))
        save(D / "tnm.json", out)
        print(row["lots"], len(products), flush=True)
    close("metadata")


import numpy as np
import rasterio as rio
from rasterio.features import geometry_mask

utm = Transformer.from_crs(5070, 26911, always_xy=True).transform


def native():
    if not W.exists():
        start()
    assert (W / ".lane-grant118").is_file()
    rows = read(D / "tnm.json")
    polys = [transform(utm, geom(x["lots"])) for x in rows]
    urls = list(dict.fromkeys(p["url"] for x in rows for p in x["products"]))
    for n, url in enumerate(urls):
        assert (
            url.startswith("https://prd-tnm.s3.amazonaws.com/") and "USGS_1M_11_" in url
        )
        path = W / url.split("/")[-1]
        if not path.exists():
            h, data = fetch(url, span=(0, 262143))
            with path.open("wb") as f:
                f.truncate(int(h["Content-Range"].split("/")[-1]))
                f.write(data)
        indices = [
            i for i, r in enumerate(rows) if any(a["url"] == url for a in r["products"])
        ]
        area = sh.union_all([polys[i].envelope for i in indices]).buffer(12)
        with rio.open(path) as src:
            assert (
                src.crs.to_epsg() == 26911
                and src.res == (1, 1)
                and src.nodata is not None
            )
            blocks = []
            for (y, x), win in src.block_windows(1):
                if not area.intersects(sh.box(*src.window_bounds(win))):
                    continue
                off = int(src.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0)
                size = int(src.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0)
                if off and size:
                    blocks.append((off, off + size - 1))
        spans = []
        for a, b in sorted(blocks):
            if spans and a - spans[-1][1] < 32768 and b - spans[-1][0] < 8000000:
                spans[-1][1] = b
            else:
                spans.append([a, b])
        print(n, path.name, len(spans), sum(b - a + 1 for a, b in spans), flush=True)
        done = W / (str(n) + ".done")
        finished = read(done) if done.exists() else []
        with path.open("r+b") as f:
            for a, b in spans:
                if [a, b] in finished:
                    continue
                _, buf = fetch(url, span=(a, b))
                f.seek(a)
                f.write(buf)
                f.flush()
                finished.append([a, b])
                save(done, finished)
        with rio.open(path) as src:
            for i in indices:
                g = polys[i]
                product = next(x for x in rows[i]["products"] if x["url"] == url)
                product["valid"] = 0
                if not g.intersects(sh.box(*src.bounds)):
                    continue
                win = rio.features.geometry_window(src, [g], pad_x=8, pad_y=8)
                z = src.read(1, window=win, masked=True).filled(np.nan)
                t = src.window_transform(win)
                mask = geometry_mask([g], z.shape, t, invert=True)
                product.update(
                    valid=int(np.isfinite(z[mask]).sum()), cells=int(mask.sum())
                )
                if i < 6 and product["valid"]:
                    np.savez(W / f"{i}-{n}.npz", z=z, affine=list(t)[:6])
        save(D / "tnm.json", rows)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        {"catalog": catalog, "native": native}[op]()
