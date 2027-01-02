import xml.etree.ElementTree as et

from .baker import D, W, get, read, save


def index():
    url = "https://prd-tnm.s3.amazonaws.com/"
    matches = []
    for prefix in ["ID_", "UT_"]:
        root = get(
            "projects" + prefix,
            url,
            **{
                "list-type": 2,
                "prefix": "StagedProducts/Elevation/1m/Projects/" + prefix,
                "delimiter": "/",
            },
        )
        for x in et.fromstring(root).findall(".//{*}CommonPrefixes/{*}Prefix"):
            name = x.text.split("/")[-2]
            if not any(
                t in name
                for t in (
                    "BlaineCaribou",
                    "Franklin",
                    "Southern",
                    "BearLake",
                    "FEMAHQ",
                    "Northern_QL",
                    "Gaps",
                    "BoxElder",
                )
            ):
                continue
            if name.startswith("UT_Southern"):
                continue
            raw = get(
                "index" + name,
                url,
                **{"list-type": 2, "prefix": x.text + "TIFF/USGS_1M_12_x4"},
            )
            if not raw:
                continue
            files = [
                x.text for x in et.fromstring(raw).findall(".//{*}Contents/{*}Key")
            ]
            new = [
                url + f
                for f in files
                if any(i in f for i in ("x46y472", "x47y470")) and f.endswith(".tif")
            ]
            print(name, len(files), new, flush=True)
            matches.extend(new)
            save(D / "products.json", matches)


def more():
    from .ends import se, sh

    url = "https://prd-tnm.s3.amazonaws.com/"
    matches = read(D / "products.json")
    for name in ["ID_Franklin_Bear_2017", "UT_BearLake_Cache_2016", "ID_FEMAHQ_2018"]:
        raw = get(
            "older" + name,
            url,
            **{
                "list-type": 2,
                "prefix": "StagedProducts/Elevation/1m/Projects/" + name + "/",
            },
        )
        if not raw:
            continue
        files = [x.text for x in et.fromstring(raw).findall(".//{*}Contents/{*}Key")]
        new = [
            url + f
            for f in files
            if any(i in f for i in ("x46y472", "x47y470")) and f.endswith(".tif")
        ]
        print(name, len(files), files[:1], new, flush=True)
        matches.extend(new)
    save(D / "products.json", sorted(set(matches)))
    for k, w in read(W / "shapes").items():
        data = get(
            k + "-halo",
            se.k.r.c.a.e.a.route.TNM,
            bbox=",".join(map(str, sh.from_wkb(w).buffer(0.005).bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
            outputFormat="JSON",
        )
        if data:
            print(k, [v["downloadURL"] for v in read(W / (k + "-halo"))["items"]])


def stage():
    import hashlib
    import shutil
    import subprocess
    from datetime import datetime, timezone
    from unittest.mock import patch

    import numpy as np
    import rasterio as rio
    from pyproj import Transformer
    from rasterio.features import geometry_mask

    from data.snowrecon_us_baker126 import recover

    from .ends import sh, transform

    def stamp():
        subprocess.run(["df", "-h", "."], check=True)
        free = shutil.disk_usage(".").free
        assert free >= 6 * 2**30
        return {"utc": datetime.now(timezone.utc).isoformat(), "free": free}

    def fetch(u, a, b):
        with patch.object(recover, "D", D):
            return recover.fetch(u, a, b)

    log = []
    for k, w in read(W / "shapes").items():
        path = W / (k + ".npy")
        if path.exists():
            continue
        g = transform(
            Transformer.from_crs(4326, 26912, always_xy=True).transform, sh.from_wkb(w)
        )
        x, y, X, Y = g.bounds
        left = 3 * np.floor((x - 60) / 3)
        top = 3 * np.ceil((Y + 60) / 3)
        z = np.full((int(top - y) + 61, int(X - left) + 61), np.nan, dtype="float32")
        lattice = None
        code = f"x{int(x // 10000)}y{int(Y // 10000) + 1}"
        urls = sorted(
            [u for u in read(D / "products.json") if code.lower() in u],
            key=lambda u: "2017" in u,
        )
        for url in urls:
            file = W / url.rsplit("/", 1)[1]
            r = {"site": k, "url": url, "before": stamp()}
            log.append(r)
            try:
                size, b = fetch(url, 0, 262143)
                with file.open("xb") as f:
                    f.truncate(size)
                    f.write(b)
                with rio.open(file) as src:
                    r.update(
                        epsg=src.crs.to_epsg(), res=src.res, source_nodata=src.nodata
                    )
                    assert r["epsg"] in (26912, 32612) and src.res == (1, 1)
                    col, row = (~src.transform) * (left, top)
                    win = rio.windows.Window(
                        round(col), round(row), z.shape[1], z.shape[0]
                    )
                    t = src.window_transform(win)
                    spans = []
                    for (iy, ix), box in src.block_windows(1):
                        if not rio.windows.intersect(box, win):
                            continue
                        off = int(
                            src.get_tag_item(f"BLOCK_OFFSET_{ix}_{iy}", "TIFF", 1) or 0
                        )
                        n = int(
                            src.get_tag_item(f"BLOCK_SIZE_{ix}_{iy}", "TIFF", 1) or 0
                        )
                        if off and n:
                            spans.append((off, off + n - 1))
                ranges = []
                for a, b in sorted(spans):
                    if (
                        ranges
                        and a - ranges[-1][1] < 160000
                        and b - ranges[-1][0] < 8000000
                    ):
                        ranges[-1][1] = b
                    else:
                        ranges.append([a, b])
                with file.open("r+b") as f:
                    for a, b in ranges:
                        _, buf = fetch(url, a, b)
                        f.seek(a)
                        f.write(buf)
                r["fetched"] = stamp()
                with rio.open(file) as src:
                    arr = src.read(1, window=win, boundless=True, masked=True).filled(
                        np.nan
                    )
                    assert arr.shape == z.shape
                    r["valid"] = int(np.isfinite(arr).sum())
                    if r["valid"]:
                        if lattice is None:
                            lattice = t
                        r["shift_m"] = max(abs(t.c - lattice.c), abs(t.f - lattice.f))
                        if r["shift_m"] < 0.001:
                            keep = np.isfinite(arr) & ~np.isfinite(z)
                            z[keep] = arr[keep]
                            r["used_cells"] = int(keep.sum())
                r["used"] = stamp()
            finally:
                file.unlink(missing_ok=True)
                r["deleted"] = stamp()
                save(D / "native-tiles.json", log)
            print(k, r.get("valid"), r.get("used_cells"), flush=True)
            if np.isfinite(z).all():
                break
        if lattice is not None:
            mask = geometry_mask([g], z.shape, lattice, invert=True)
            meta = {
                "transform": list(lattice)[:6],
                "sha256": hashlib.sha256(z.tobytes()).hexdigest(),
                "required": int(mask.sum()),
                "missing": int((mask & ~np.isfinite(z)).sum()),
            }
            print(meta, flush=True)
            save(W / (k + ".grid"), meta)
            np.save(path, z)


def sweep():
    import hashlib
    from unittest.mock import patch

    import numpy as np
    import snowrecon_idwa110 as prev
    from affine import Affine
    from snowrecon_id83 import travel

    from .ends import scan, sh

    roads = W.resolve() / "tiger"
    roads.mkdir(exist_ok=True)
    for path in [
        scan.CACHE / "tl_2025_us_county.zip",
        *scan.CACHE.glob("tl_2025_16*_roads.zip"),
        W / "tl_2025_16029_roads.zip",
    ]:
        dst = roads / path.name
        if not dst.exists():
            dst.symlink_to(path.resolve())
    geos = {k: sh.from_wkb(w) for k, w in read(W / "shapes").items()}
    distances = travel(geos)
    data = {}
    with patch.object(prev, "W", W):
        sw = prev.pinned()
        for key, geo in geos.items():
            meta = read(W / (key + ".grid"))
            r = data[key] = {"grid": meta, "travel": distances[key]}
            fit = scan.gate.site_fit(geo)
            print(key, fit["floor_m"], distances[key], flush=True)
            assert fit["floor_m"] == read(D / "blocks.json")[key]["floor_m"]
            if meta["missing"]:
                continue
            t = Affine(*meta["transform"])
            z = np.load(W / (key + ".npy"))
            assert hashlib.sha256(z.tobytes()).hexdigest() == meta["sha256"]
            _, p, _ = sw.rt.project(prev.m.f.n.row(key, geo))
            mask = sw.geometry_mask([p], z.shape, t, invert=True)
            assert mask.sum() == meta["required"]
            r.update(
                min_m=float(z[mask].min()),
                max_m=float(z[mask].max()),
                above_floor_m=float(z[mask].max()) - fit["floor_m"],
            )
            with patch.object(prev.m.f.n.w, "CACHE", roads):
                r["measurement"] = prev.sweep(sw, key, geo, fit, distances[key], z, t)
            print(
                r["measurement"]["longest"],
                r["measurement"]["above_within"],
                r["above_floor_m"],
                flush=True,
            )
            save(D / "native.json", data)
    save(D / "native.json", data)


def components():
    from unittest.mock import patch

    import numpy as np
    import snowrecon_eor_routes120 as routes
    from affine import Affine

    from .ends import sh

    data = read(D / "native.json")
    for key, r in data.items():
        p = sh.from_wkb(read(W / "shapes")[key])
        job = routes.n.row(key, p)
        epsg, area, inv = routes.q.mt.rt.project(job)
        raw = np.load(W / (key + ".npy"))
        t = Affine(*r["grid"]["transform"])
        win = raw, t, job, area, inv
        s = r["measurement"]
        grid = routes.route_grid(raw, t, epsg)
        with (
            patch.object(routes.loop, "smaller", return_value=grid),
            patch.object(routes, "grid", return_value=(raw, t, area, None)),
            patch.object(routes, "inv", inv),
            patch.object(routes, "route_grid", return_value=grid),
            patch.object(routes.n.w, "CACHE", W.resolve() / "tiger"),
        ):
            r["components"] = routes.all_stops({"fit": s["fit"], "stops": s})
            r["terrain"] = routes.terrain(win, s)
            print(key, r["components"], r["terrain"], flush=True)
            r["route"] = routes.q.paths(win, s)
            print(r["route"]["clear"], r["route"]["exposure"], flush=True)
        save(D / "native.json", data)
