"""#689 on native cells only. No tile or road writes to shared stores."""

from desk118 import *
import rasterio


from native118 import Serial
from run120 import m, metered, requests
import sys


def run(stage):
    rows = m.load(stage)
    assert m.load("calibration") == get117("calibration")
    m.validate(m.W, m.shared)
    cat = {}
    if stage == "uintas":
        rows = [r for r in rows if r["shortlist"]]
        missing = []
        for v in rows:
            p = sh.geometry.shape(v["geometry"])
            urls = sorted(set(b.products("UT", p)))
            if urls:
                cat[v["key"]] = dict(
                    bounds=transform(grid.inv, p.buffer(65)).bounds,
                    source="USGS project index",
                    tnm=[dict(url=url, valid_cells=None) for url in urls],
                )
            else:
                missing.append(v)
        if missing and (m.D / "uintas-catalog.json").exists():
            prior = m.load("uintas-catalog")
            for v in missing:
                cat[v["key"]] = prior[v["key"]]
            missing = []
        if missing:
            p = sh.union_all([sh.geometry.shape(v["geometry"]) for v in missing])
            bounds = transform(grid.inv, p.buffer(65)).bounds
            try:
                d = requests.get(
                    "https://tnmaccess.nationalmap.gov/api/v1/products",
                    params=dict(
                        datasets="Digital Elevation Model (DEM) 1 meter",
                        bbox=",".join(map(str, bounds)),
                        max=100,
                        outputFormat="JSON",
                    ),
                ).json()
                assert d["total"] == len(d["items"])
                item = dict(
                    bounds=bounds,
                    source="TNM combined extent",
                    tnm=[
                        dict(url=i["downloadURL"], valid_cells=i.get("validCellCount"))
                        for i in d["items"]
                    ],
                )
            except Exception as ex:
                item = dict(bounds=bounds, error=type(ex).__name__, tnm=[])
            for v in missing:
                cat[v["key"]] = item
    for v in rows if stage == "weber" else []:
        if v["fit_status"] != "qualified":
            continue
        p = sh.geometry.shape(v["geometry"])
        bounds = transform(grid.inv, p.buffer(65)).bounds
        try:
            d = requests.get(
                "https://tnmaccess.nationalmap.gov/api/v1/products",
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, bounds)),
                    max=100,
                    outputFormat="JSON",
                ),
            ).json()
            assert d["total"] == len(d["items"])
            cat[v["key"]] = dict(
                bounds=bounds,
                tnm=[
                    dict(url=i["downloadURL"], valid_cells=i.get("validCellCount"))
                    for i in d["items"]
                ],
            )
        except Exception as ex:
            cat[v["key"]] = dict(bounds=bounds, error=type(ex).__name__, tnm=[])
        item = cat[v["key"]]
        if not item["tnm"]:
            urls = set(b.products("UT", p))
            if stage == "weber":
                urls.update(
                    q["url"] for q in read("data/ut118/catalog.json")[v["key"]]["tnm"]
                )
            item.update(
                backup="cached USGS project index",
                tnm=[dict(url=url, valid_cells=None) for url in sorted(urls)],
            )
    m.save(stage + "-catalog", cat)
    result = {}
    original = b.stops
    for v in rows:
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
            for root in (m.W, grid.W, Path(".west/ut72")):
                if (root / f"{filename}.{lo}-{hi}").exists() and (
                    root / filename
                ).is_file():
                    row["cached_bytes"] += hi - lo + 1
                    if root != m.W:
                        dest = m.W / filename
                        with (root / filename).open("rb") as src, dest.open(
                            "r+b" if dest.exists() else "wb"
                        ) as dst:
                            src.seek(lo)
                            dst.seek(lo)
                            buf = src.read(hi - lo + 1)
                            assert len(buf) == hi - lo + 1
                            dst.write(buf)
                        (m.W / f"{filename}.{lo}-{hi}").touch()
                    return m.W / filename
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
            if not urls:
                row["status"] = "no eligible native grid"
                continue
            if m.stamp()["free_kib"] < 6 * 2**20:
                raise RuntimeError("queued_disk")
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
            m.save(stage + "-results", result)


def roadfile(code):
    name = f"tl_2025_{code}_roads.zip"
    for root in (grid.CACHE, grid.W, m.W):
        if (root / name).exists():
            return root / name
    data = requests.get(
        "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name
    ).content
    assert data.startswith(b"PK")
    (m.W / name).write_bytes(data)
    return m.W / name


if __name__ == "__main__":
    with metered(), patch.object(n.lidar, "get", requests.get), patch.object(
        n.lidar, "W", m.W
    ), patch.object(n.mosaic, "W", m.W), patch.object(b, "W", m.W), patch.object(
        n.measure, "roadfile", roadfile
    ):
        run(sys.argv[1])
