"""#689 on native cells only. No tile or road writes to shared stores."""

from desk118 import *
import rasterio


class Serial:
    def __init__(self, *a):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def map(self, fn, todo):
        return map(fn, todo)


def run():
    assert m.load("calibration") == get117("calibration")
    assert m.load("disk")["cleanup"][-1]["stage"] == "metadata"
    m.validate(m.W, m.shared)
    cat = m.load("catalog")
    result = {}
    original = b.stops
    for v in m.load("desk"):
        k = v["key"]
        start = m.load("disk")["bytes"]
        row = dict(
            scope=v["scope"], status="missing_cache", cached_bytes=0, products=[]
        )
        result[k] = row

        def capture(*a, **kw):
            rec = original(*a, **kw)
            row["endpoints"] = rec
            return rec

        def window(url, lo, hi):
            # Sparse files without the matching verified range marker are never reused.
            filename = url.split("/")[-1]
            for root in (grid.W, Path(".west/ut72"), m.W):
                if (root / f"{filename}.{lo}-{hi}").exists() and (
                    root / filename
                ).is_file():
                    row["cached_bytes"] += hi - lo + 1
                    return root / filename
            return n.lidar.window(url, lo, hi)

        try:
            if v["scope"] == "missing_cache" or v["fit_status"] != "qualified":
                continue
            p = sh.geometry.shape(v["geometry"])
            urls = []
            for q in cat[k]["tnm"]:
                u = q["url"]
                if not u.startswith(
                    "https://prd-tnm.s3.amazonaws.com/"
                ) or not u.endswith(".tif"):
                    continue
                info = dict(url=u, valid_cells=q["valid_cells"])
                row["products"].append(info)
                if q["valid_cells"] == 0:
                    info["status"] = "empty product"
                    continue
                with rasterio.open(window(u, 0, 131071)) as ds:
                    info.update(
                        epsg=ds.crs.to_epsg(),
                        resolution=ds.res,
                        valid_percent=ds.tags(1).get("STATISTICS_VALID_PERCENT"),
                    )
                    if (
                        info["valid_percent"] is not None
                        and float(info["valid_percent"]) == 0
                    ):
                        info["status"] = "empty product"
                        continue
                    if (
                        ds.crs.to_epsg() not in (26912, 32612)
                        or ds.res != (1, 1)
                        or any(
                            abs(x - round(x)) >= 0.001
                            for x in (ds.transform.c, ds.transform.f)
                        )
                    ):
                        info["status"] = "native grid mismatch"
                        continue
                info["status"] = "eligible"
                urls.append(u)
            with patch.object(b, "products", return_value=urls), patch.object(
                b, "ThreadPoolExecutor", Serial
            ), patch.object(b, "stops", capture), patch.object(
                n.mosaic, "window", window
            ):
                data = b.measure(k, p)
            row.update(data)
            for w in data["grid"]["windows"]:
                info = next(x for x in row["products"] if x["url"] == w["url"])
                info.update(
                    contributed_cells=w["cells"],
                    status="used" if w["cells"] else "no contribution",
                )
            if data["grid"]["missing"]:
                row["status"] = "pending_lidar"
            else:
                assert data["fit"] == v["available_fit"]
                row["status"] = (
                    "no supported stop"
                    if not data["stops"]["supported"]
                    else "Rule 10 unresolved"
                )
        except Exception as ex:
            import traceback

            print(
                type(ex).__name__,
                [(x.name, x.lineno) for x in traceback.extract_tb(ex.__traceback__)],
                flush=True,
            )
            row["status"] = (
                "queued_disk" if str(ex) == "queued_disk" else type(ex).__name__
            )
        finally:
            row["new_bytes"] = m.load("disk")["bytes"] - start
            print(k, row["status"], row["new_bytes"], flush=True)
            m.save("results", result)


if __name__ == "__main__":
    with patch.object(n.lidar, "get", m.get), patch.object(
        n.lidar, "W", m.W
    ), patch.object(n.mosaic, "W", m.W), patch.object(b, "W", m.W), patch.object(
        n.measure, "get", side_effect=RuntimeError("missing cached roads")
    ):
        run()
