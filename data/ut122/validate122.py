"""Count actual finite cells on the retained footprint and its required five-metre margin."""

from run122 import m, meter, old, requests, read
from unittest.mock import patch
import native121 as serial, numpy as np, shapely as sh, rasterio
from rasterio.features import geometry_mask

n = serial.n


def check(v, urls):
    k = v["key"]
    p = sh.geometry.shape(v["geometry"])
    out = dict(tiles=[], cached_bytes=0)
    valid = None
    for u in sorted(set(urls)):
        assert u.startswith("https://prd-tnm.s3.amazonaws.com/") and u.endswith(".tif")
        before = m.load("disk")["bytes"]
        row = dict(url=u, start=m.stamp())
        out["tiles"].append(row)
        folder = m.W / k
        try:
            with serial.tiles(out) as window:
                path = window(u, 0, 131071)
                with rasterio.open(path) as ds:
                    t = ds.transform
                    row.update(
                        origin=[t.c, t.f], epsg=ds.crs.to_epsg(), resolution=ds.res
                    )
                    if (
                        ds.res != (1, 1)
                        or row["epsg"] not in (26912, 32612)
                        or max(abs(x - round(x)) for x in row["origin"]) >= 0.001
                    ):
                        row["status"] = "native grid mismatch"
                        continue
                n.mosaic.acquire(k, p, [u], serial.Serial(), 32612)
                info = read(folder / "block.info")
                z = np.load(folder / "block.npy")
                x, _, _, y = info["bounds"]
                mask = geometry_mask(
                    [p.buffer(5)],
                    z.shape,
                    rasterio.transform.from_origin(x, y, 1, 1),
                    invert=True,
                )
                if valid is None:
                    valid = np.zeros_like(mask)
                cells = np.isfinite(z) & mask
                assert int(cells.sum()) == info["required"] - info["missing"]
                row.update(
                    status="checked",
                    windows=info["windows"],
                    valid=int(cells.sum()),
                    added=int((cells & ~valid).sum()),
                )
                valid |= cells
                out.update(
                    required=info["required"],
                    valid=int(valid.sum()),
                    missing=info["required"] - int(valid.sum()),
                )
        except Exception as e:
            row["status"] = type(e).__name__
        finally:
            for name in ("block.npy", "block.info"):
                (folder / name).unlink(missing_ok=True)
            assert not (m.W / u.split("/")[-1]).exists()
            row.update(deleted=m.stamp(), bytes=m.load("disk")["bytes"] - before)
            print(k, row["status"], row.get("added"), flush=True)
    return out


if __name__ == "__main__":
    catalog = m.load("catalog")
    assert len(catalog) == 7
    results = {}
    m.validate(m.W, m.shared)
    with meter.metered(), patch.object(serial, "m", m), patch.object(
        n.lidar, "get", requests.get
    ), patch.object(n.lidar, "W", m.W), patch.object(n.mosaic, "W", m.W):
        for v in old("uintas"):
            k = v["key"]
            if k not in catalog:
                continue
            urls = [x["url"] for x in old("uintas-results")[k]["products"]] + [
                x["url"] for x in catalog[k].get("items", []) if x["valid"] != 0
            ]
            if urls:
                results[k] = check(v, urls)
                m.save("coverage", results)
