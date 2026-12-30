"""Native 3DEP pixel checks and R0-only follow-up on previously enumerated layouts."""

from pathlib import Path
import os, json, hashlib, subprocess, requests
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import shapely as sh
from shapely.ops import transform
import rasterio as rio
import snowrecon_lidar_ept_path as e
import snowrecon_neighbour_evidence as n
import snowrecon_us_gates as us

ROOT = e.ROOT
W = Path(os.getenv("NV40_WORK", "/tmp/nv40"))
OUT = ROOT / "data/snowrecon_us_nv_mt_lidar"
A = "OBW-NV-40878908197ABB81"
B = "NV-ELKO-7070007-7080091"
C = "R2-NV-8090013"
PIN = "fc3a503a82f56c3c56d0a816063fad86973ea844"
BASE = ROOT / "data/snowrecon_us_lidar_ept"
read = n.read
save = e.save


def pinned(k):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_blocks_ut_nv_id/" + k + ".json"], cwd=ROOT
        )
    )


def scope():
    a = [x["lots"] for x in read(BASE / "layouts.json")["parents"][A]["alternatives"]]
    b = pinned("layouts")
    keys = [
        k
        for k in pinned("sites")[B]["layouts"]
        if next(iter(b[k]["fits"].values()))["status"] == "pending_retry"
    ]
    c = next(r["plans"] for r in n.plans() if r["id"] == C)
    return {A: a, B: keys, C: c}


def start(name):
    W.mkdir(exist_ok=True, parents=True)
    e.guard()
    e.WORK = W / name
    e.WORK.mkdir(exist_ok=True)


def geometry():
    from unittest.mock import patch

    start("survey")
    s = scope()
    lots = sorted({i for k in s[A] + s[B] for i in k.split("+")})
    url = read(n.OUT / "adjacency.json")["lots"]["7070007"]["url"]
    n.WORK = W / "geo"
    with patch.object(n, "targets", return_value={url: lots}), patch.object(
        n.audit, "reserve", e.charge
    ):
        n.footprints()
    geo = n.geometries()
    print("Received lot geometries", len(geo))
    assert set(geo) == set(lots)
    area = sh.union_all(list(geo.values()))

    e.get(
        "tnm",
        e.TNM,
        dict(
            bbox=",".join(map(str, area.buffer(0.002).bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
            outputFormat="JSON",
        ),
    )


def catalog():
    start("survey")
    urls = read(BASE / "sources.json")["sites"][A]["catalog"]["products"]
    if (e.WORK / "tnm").exists() and e.proof("tnm")["http"] == 200:
        urls += [x["downloadURL"] for x in e.load("tnm")["items"]]

    def probe(url):
        f = url.split("/")[-1]
        with requests.get(url, headers={"Range": "bytes=0-4095"}, stream=True, timeout=60) as r:
            r.raise_for_status()
            assert r.status_code == 206
            data = r.raw.read(4096)
            e.charge(len(data))
            size = int(r.headers["Content-Range"].split("/")[-1])
            info = dict(
                url=url,
                id=f,
                bytes=size,
                cog=b"LAYOUT=IFDS_BEFORE_DATA" in data,
                format="GeoTIFF",
                etag=r.headers["ETag"],
            )
            save(e.WORK / (f + ".info"), info)
            print(f, size, info["cog"])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(probe, sorted(set(urls))))


def tiles():
    return [read(f) for f in sorted((W / "survey").glob("*.tif.info"))]


def download(t):
    import time

    size = t["bytes"]
    path = e.WORK / t["id"]
    if size > 2**31:
        raise ValueError(f"tile_exceeds_meter ({size})")
    if path.exists():
        return path
    if e.guard() - size < 5 * 2**30:
        raise RuntimeError("disk guard")
    part = path.with_suffix(".part")

    def fetch(i):
        count = min(size - i, 8 * 2**20)
        flag = e.WORK / (path.name + "." + str(i))
        if flag.exists():
            return
        for attempt in range(4):
            try:
                with requests.get(
                    t["url"],
                    headers={"Range": f"bytes={i}-{i+count-1}", "If-Match": t["etag"]},
                    stream=True,
                    timeout=60,
                ) as r:
                    assert (
                        r.status_code == 206
                        and r.headers["Content-Range"] == f"bytes {i}-{i+count-1}/{size}"
                    )
                    with part.open("r+b") as out:
                        out.seek(i)
                        for chunk in r.iter_content(65536):
                            e.charge(len(chunk))
                            out.write(chunk)
                        assert out.tell() == i + count
                flag.touch()
                return
            except (requests.RequestException, AssertionError):
                if attempt == 3:
                    raise
                time.sleep(2**attempt)

    part.touch()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, range(0, size, 8 * 2**20)))
    assert part.stat().st_size == size
    if "-" not in t["etag"]:
        with part.open("rb") as f:
            h = hashlib.md5()
            for block in iter(lambda: f.read(2**20), b""):
                h.update(block)
        assert h.hexdigest() == t["etag"].strip('"')
    part.replace(path)
    return path


def identity(path):
    h = hashlib.sha256()
    with rio.open(path) as d:
        for y in range(0, d.height, 256):
            h.update(
                d.read(1, window=rio.windows.Window(0, y, d.width, min(256, d.height - y))).tobytes()
            )
        return dict(
            sha256=h.hexdigest(),
            shape=d.shape,
            dtype=d.dtypes[0],
            nodata=d.nodata,
            crs=d.crs.to_string(),
            transform=list(d.transform),
        )


def convert(path, dest):
    from rasterio.shutil import copy

    if e.guard() - path.stat().st_size < 5 * 2**30:
        raise RuntimeError("disk guard")
    copy(
        path, dest, driver="COG", compress="ZSTD", level=3, num_threads=2, overview_resampling="NEAREST"
    )
    with rio.open(dest) as d:
        assert d.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
    original, local = identity(path), identity(dest)
    if original != local:
        raise ValueError("pixel identity")
    return original, local


def native():
    start("native")
    for t in sorted(tiles(), key=lambda t: (t["cog"], "x63" not in t["id"])):
        info = e.WORK / (t["id"] + ".proof")
        if info.exists():
            continue
        path = download(t)
        if t["cog"]:
            with rio.open(path) as ds:
                assert ds.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
            left = right = identity(path)
        else:
            left, right = convert(path, path.with_suffix(".cog.tif"))
        save(
            info,
            dict(
                t,
                native=left,
                local=right,
                operation="published COG" if t["cog"] else "lossless COG conversion",
            ),
        )
        if not t["cog"]:
            path.unlink()
        print(t["id"], left, flush=True)


def cards():
    for uid, file in [
        (A, "snowrecon_us/lidar-id-south-nv"),
        (B, "nevada/index"),
        (C, "snowrecon_us/r2-shadow/nv"),
    ]:
        yield uid, next(
            r for r in read(ROOT / "docs" / (file + ".json"))["rows"] if r["snowrecon_id"] == uid
        )


def fit(lat, lon):
    fit = us.floor(lat, lon)
    fit["stations"] = [dict(s) for s in fit["stations"]]
    for s in fit["stations"]:
        s["distance_km"] = us.sl.distance((lat, lon), us.inventory()[s["id"]][2])
        assert s["ghcn_id"].startswith("USS") and s["id"].endswith(":SNTL") and s["distance_km"] <= 60
    if fit["n"] < 6:
        assert fit["floor_m"] is None
        fit["reason"] = f"no_R0_floor (n={fit['n']} GHCN SNTL within 60 km; AWDB location-blocked)"
    return dict(fit, lat=lat, lon=lon)


def floors():
    start("survey")
    out = {k: fit(c["lat"], c["lon"]) for k, c in cards()}
    for k, r in out.items():
        print(k, r["floor_m"], r["n"], r["r2"], [x["ghcn_id"] for x in r["stations"]])
    save(W / "floors", out)


MSLT = "https://utility.arcgis.com/usrsvcs/servers/b15be921821140888918f66675c24b1b/rest/services/GEOINFO/LidarInventory/MapServer/0"


def montana():
    start("survey")
    jobs = {"mtfield": (MSLT, dict(f="json"))}
    for uid in read(BASE / "layouts.json")["top"]:
        k = uid[4:6]
        bbox = read(BASE / "sources.json")["sites"][uid]["bbox"]
        for d, ds in [
            ("dem", "Digital Elevation Model (DEM) 1 meter"),
            ("lpc", "Lidar Point Cloud (LPC)"),
        ]:
            jobs[d + k] = (e.TNM, dict(datasets=ds, bbox=bbox, max=100, outputFormat="JSON"))
        for name, service in [("projects", e.MT), ("tile", MSLT)]:
            jobs[name + k] = (
                service + "/query",
                dict(
                    f="json",
                    geometry=bbox,
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    returnGeometry="false",
                    outFields=(
                        "Tile_ID,ProjName,AcquisitionDate"
                        if name == "tile"
                        else "ProjectName,CollectionStatus,ProjectDownload"
                    ),
                ),
            )
    with ThreadPoolExecutor(4) as pool:
        for r in [pool.submit(e.get, k, *v) for k, v in jobs.items()]:
            r.result()


def clip():
    start("survey")
    n.WORK = W / "geo"
    geo = n.geometries()
    area = sh.union_all(list(geo.values()))
    out = {}
    for i, url in enumerate(dict.fromkeys([n.ob.mt.west.PAD, pinned("land")["url"]])):
        e.get(
            "mask" + str(i),
            url + "/query",
            dict(
                f="geojson",
                geometry=",".join(map(str, area.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                outSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="Own_Type <> 'PVT' OR Own_Type IS NULL",
                returnGeometry="true",
                outFields="OBJECTID",
            ),
        )
        d = e.load("mask" + str(i))

        assert not (
            d.get("exceededTransferLimit") or d.get("properties", {}).get("exceededTransferLimit")
        )
        mask = sh.union_all(
            [
                sh.make_valid(sh.geometry.shape(f["geometry"])).intersection(area.envelope)
                for f in d["features"]
            ]
        )
        fwd = n.w.projector(area.centroid.x)[0]
        for k, g in geo.items():
            cut = g.intersection(mask)
            out.setdefault(k, []).append(
                dict(
                    geometry=sh.geometry.mapping(g.difference(mask)),
                    overlap=n.ob.overlap(transform(fwd, g), transform(fwd, cut)) if cut.area else None,
                )
            )
    save(W / "landcheck", out)


def mt_retry():
    start("survey")
    jobs = {"quads": ("https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/",)}
    for k in ["dem28", "lpc32"]:
        p = e.proof(k)["params"]
        p.update(bbox=",".join(str(round(float(x), 5)) for x in p["bbox"].split(",")), max=500)
        jobs[k + "b"] = (e.TNM, p)
    for uid, v in read(BASE / "sources.json")["sites"].items():
        if uid.startswith("FSE"):
            for p in v["projects"]:
                if p["intersects"] and p.get("range_probe"):
                    url = p["range_probe"]["url"]
                    jobs["zip" + p["project"]] = (url, None, 65536, {"Range": "bytes=-65536"})
                    jobs["dir" + p["project"]] = (url.split("Mosaics")[0],)
    with ThreadPoolExecutor(4) as pool:
        for f in [pool.submit(e.get, k, *args) for k, args in jobs.items()]:
            f.result()


QUADS = {"28": ["45112h1", "46112a1"], "32": ["46112c5"]}


def quads():
    start("survey")
    jobs = {}
    for k, ids in QUADS.items():
        for code in ids:
            jobs[code] = (
                e.proof("quads")["url"] + code + ".zip",
                None,
                200000,
                {"Range": "bytes=-131072"},
            )
        for dataset, ds in [
            ("dem", "Digital Elevation Model (DEM) 1 meter"),
            ("lpc", "Lidar Point Cloud (LPC)"),
        ]:
            params = e.proof(dataset + k)["params"]
            params["bbox"] = ",".join(str(round(float(x), 4)) for x in params["bbox"].split(","))
            jobs[dataset + k + "c"] = (e.TNM, dict(bbox=params["bbox"], datasets=ds, max=50))
    with ThreadPoolExecutor(4) as pool:
        for f in [pool.submit(e.get, k, *args) for k, args in jobs.items()]:
            f.result()


def quad_tiles():
    import re, zipfile, io

    survey = W / "survey"
    for k, ids in QUADS.items():
        for code in ids:
            size = int(
                re.search(
                    r'(\d+) <A HREF="[^"]+">' + code + r".zip", (survey / "quads").read_text()
                ).group(1)
            )
            directory = (survey / code).read_bytes()
            for t in zipfile.ZipFile(io.BytesIO(directory)).infolist():
                if t.filename.endswith("_HFDEM.tif") and t.filename.startswith(("JEFFERSON", "POWELL")):
                    yield k, dict(
                        url=read(survey / (code + ".meta"))["url"],
                        id=t.filename,
                        bytes=t.file_size,
                        compressed=t.compress_size,
                        method=t.compress_type,
                        offset=t.header_offset + size - len(directory),
                        crc=t.CRC,
                        archive_bytes=size,
                    )


def part(t, i, count):
    import time

    for attempt in range(4):
        try:
            with requests.get(
                t["url"], headers={"Range": f"bytes={i}-{i+count-1}"}, stream=True, timeout=70
            ) as r:
                assert (
                    r.status_code == 206
                    and r.headers["Content-Range"].lower()
                    == f"bytes {i}-{i+count-1}/{t['archive_bytes']}"
                )
                data = bytearray()
                for chunk in r.iter_content(65536):
                    e.charge(len(chunk))
                    data.extend(chunk)
                assert len(data) == count
                return data
        except (requests.RequestException, AssertionError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def body(t):
    import struct

    head = part(t, t["offset"], 1024)
    assert head[:4] == b"PK\x03\x04"
    length, extra = struct.unpack_from("<HH", head, 26)
    assert head[30 : 30 + length].decode() == t["id"]
    return t["offset"] + 30 + length + extra


def mt_native(only=None):
    import zlib

    start("montana")
    for k, t in quad_tiles():
        if only and k != only:
            continue
        path = e.WORK / (k + t["id"].replace("/", "_"))
        info = path.with_suffix(".proof")
        if info.exists():
            continue
        if e.guard() - 2 * t["bytes"] < 5 * 2**30:
            raise RuntimeError("disk guard")
        if not path.exists():
            base = body(t)
            d = zlib.decompressobj(-15)
            crc = 0
            with path.with_suffix(".tmp").open("wb") as f, ThreadPoolExecutor(8) as pool:
                step = 8 * 2**20

                def getpiece(i):
                    piece = e.WORK / (path.name + str(i))
                    if not piece.exists():
                        raw = part(t, base + i, min(step, t["compressed"] - i))
                        piece.write_bytes(raw)
                    return piece

                for piece in pool.map(getpiece, range(0, t["compressed"], step)):
                    data = piece.read_bytes()
                    chunk = d.decompress(data)
                    crc = zlib.crc32(chunk, crc)
                    f.write(chunk)
            assert d.eof and crc == t["crc"] and path.with_suffix(".tmp").stat().st_size == t["bytes"]
            path.with_suffix(".tmp").replace(path)
        for piece in e.WORK.glob(path.name + "[0-9]*"):
            piece.unlink()
        dest = path.with_suffix(".cog.tif")
        left, right = convert(path, dest)
        print(k, left, flush=True)
        save(
            info,
            dict(t, native=left, local=right, operation="lossless COG conversion", format="GeoTIFF"),
        )
        path.unlink()


def mosaic(uid, polygon, files):
    from rasterio.warp import transform_bounds, reproject, Resampling
    from math import floor, ceil

    epsg, p, _ = n.audit.route.project(n.row(uid, polygon))
    a, b, c, d = p.buffer(150).bounds
    a, b, c, d = floor(a / 3) * 3, floor(b / 3) * 3, ceil(c / 3) * 3, ceil(d / 3) * 3
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.full(((d - b) // 3, (c - a) // 3), np.nan, dtype="float32")
    counts = {}
    for name, path in files:
        with rio.open(path) as src:
            assert src.crs and src.res[0] * src.crs.linear_units_factor[1] <= 1.001
            win = rio.windows.from_bounds(
                *transform_bounds(epsg, src.crs, a - 10, b - 10, c + 10, d + 10), src.transform
            )
            if not rio.windows.intersect(win, rio.windows.Window(0, 0, src.width, src.height)):
                continue
            win = (
                win.intersection(rio.windows.Window(0, 0, src.width, src.height))
                .round_offsets()
                .round_lengths()
            )
            raw = src.read(1, window=win, masked=True).astype("float32").filled(np.nan)
            tmp = np.empty_like(z)
            reproject(
                raw,
                tmp,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=epsg,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            fill = np.isnan(z) & np.isfinite(tmp)
            counts[name] = int(fill.sum())
            np.copyto(z, tmp, where=fill)
    e.guard()
    np.save(W / (uid + ".npy"), z)
    save(
        W / (uid + ".info"),
        dict(
            epsg=epsg,
            bounds=[a, b, c, d],
            grid_m=3,
            filled_cells=counts,
            sha256=hashlib.sha256(z.tobytes()).hexdigest(),
        ),
    )
    print(uid, counts, flush=True)


def nvgrid():
    files = []
    for t in sorted(
        tiles(), key=lambda x: ("USFSR4" not in x["id"], "EastCentral" not in x["id"], x["id"])
    ):
        path = W / "native" / t["id"]
        assert read(Path(str(path) + ".proof"))["native"] == read(Path(str(path) + ".proof"))["local"]
        files.append((t["id"], path if t["cog"] else path.with_suffix(".cog.tif")))
    n.WORK = W / "geo"
    mosaic("NV", sh.union_all(list(n.geometries().values())), files)


def evaluate(job, grid):
    import snowrecon_lidar_complete as lc

    z, t = grid
    r = lc.evaluate(job, grid, True)
    if r["status"] != "measured":
        return r
    _, p, _ = n.audit.route.project(job)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    steep = slope > 35
    mask = n.audit.geometry_mask([p], z.shape, t, invert=True)
    r["steep_pct"] = 100 * float(steep[mask].mean())
    r["upslope_steep_within_100m"] = None
    if r["descent"]:
        from scipy.ndimage import distance_transform_edt

        line = transform(n.w.projector(job["lon"])[0], sh.LineString(r["descent"]["polyline"]))
        route = n.audit.geometry_mask([line], z.shape, t, invert=True, all_touched=True)
        distance, indices = distance_transform_edt(~route, return_indices=True)
        r["upslope_steep_within_100m"] = bool(
            np.any((distance * t.a <= 100) & steep & (z > z[tuple(indices)]))
        )
    for key in ["cat", "descent"]:
        if r[key] and not job["snowrecon_id"].startswith("FSE"):
            r[key].pop("polyline")
    return r


def measure(shard=0, count=1):
    n.WORK = W
    land = read(W / "landcheck")
    geo = {k: sh.geometry.shape(v[0]["geometry"]) for k, v in land.items()}
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    fwd = n.w.projector(area.centroid.x)[0]
    fit = read(W / "floors")[A]
    assert fit["floor_m"] == read(W / "floors")[B]["floor_m"] == 2442.5921944246443
    keys = scope()
    assert set(keys[B]) <= set(keys[A])
    for i, k in enumerate(sorted(keys[A], key=lambda k: (k not in keys[B], k.count("+"), k))):
        path = W / (k + ".result")
        if i % count != shard or path.exists():
            continue
        e.guard()
        p = sh.union_all([geo[x] for x in k.split("+")])
        job = dict(n.row(k, p), floor_m=fit["floor_m"], road_m=transform(fwd, p).distance(roads))
        grid = n.window(job)
        assert grid and grid[1] == ["NV"]
        result = evaluate(job, grid[0])
        result["boundary_review"] = any(
            (land[x][0]["overlap"] or {}).get("status") == "boundary_review" for x in k.split("+")
        )
        result["disconnected"] = p.geom_type != "Polygon"
        save(path, result)
        print(i, k, result.get("assessment"), result.get("return_m"), flush=True)


def mt_rows():
    top = read(BASE / "layouts.json")["top"]
    return {
        x["snowrecon_id"]: x
        for x in read(ROOT / "docs/snowrecon_us/fs-edge/mt.json")["rows"]
        if x["snowrecon_id"] in top
    }


def mt_measure(k):
    e.guard()
    uid, r = next((uid, r) for uid, r in mt_rows().items() if uid[4:6] == k)
    files = []
    for proof in sorted((W / "montana").glob(k + "*.proof"), reverse=True):
        info = read(proof)
        assert info["native"] == info["local"]
        files.append(
            (
                info["id"],
                (
                    proof.with_suffix(".chip.tif")
                    if proof.with_suffix(".chip.tif").exists()
                    else proof.with_suffix(".cog.tif")
                ),
            )
        )
    assert len(files) == 2
    n.WORK = W
    if k == "28":
        # Split quads of one acquisition have complementary pixel masks.
        # Join native pixels first. Separate warps lose support at the cutline.
        from rasterio.merge import merge

        paths = [path for _, path in files]
        with rio.open(paths[0]) as first, rio.open(paths[1]) as second:
            assert first.crs == second.crs and first.res == second.res
            offset = ~first.transform * (second.transform.c, second.transform.f)
            assert all(abs(x - round(x)) < 1e-6 for x in offset)
        joined = W / "Jefferson.tif"
        merge(paths, nodata=np.nan, dst_path=joined)
        files = [(" + ".join(name for name, _ in files), joined)]
    mosaic(k, sh.geometry.shape(r["geometry"]), files)
    grid = n.window(r)
    if not grid:
        info = read(W / (k + ".info"))
        z = np.load(W / (k + ".npy"))
        a, _, _, d = info["bounds"]
        _, p, _ = n.audit.route.project(r)
        t = rio.transform.from_origin(a, d, 3, 3)
        required = n.audit.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        gaps = required & ~np.isfinite(z)
        missing = int(gaps.sum())
        total = int(required.sum())
        assert missing > 0
        result = dict(
            status="pending",
            missing_cells=missing,
            required_cells=total,
            missing_grid_indices=np.argwhere(gaps).tolist(),
            reason=f"Native quadrangle seam leaves {missing} of {total} required 3 m cells missing on footprint plus 5 m. No gap filling",
            host="ftpgeoinfo.msl.mt.gov",
        )
    else:
        assert grid[1] == [k]
        result = evaluate(r, grid[0])
        if result["status"] == "pending":
            result["host"] = "ftpgeoinfo.msl.mt.gov"
    result.update(id=uid, lots=r["lots"], floor_m=r["floor_m"], grid=k)
    print(uid, result.get("assessment"), result.get("return_m"), result.get("reason"))
    save(W / (k + ".top"), result)


def stations():
    out = read(W / "floors")
    for uid, fit in out.items():
        fit["excluded"] = []
        for t, (key, _, pos) in sorted(us.inventory().items()):
            km = us.sl.distance((fit["lat"], fit["lon"]), pos)
            if km <= 60 and not us.annual(t):
                fit["excluded"].append(
                    dict(
                        id=t,
                        ghcn_id=key,
                        distance_km=km,
                        reason="Does not meet the shared complete-winter SNWD requirement",
                    )
                )
    return out


def nv_results():
    from collections import Counter

    keys = scope()
    land = read(W / "landcheck")
    travel = read(n.OUT / "travel.json")
    rows = {}
    for k in keys[A]:
        v = read(W / (k + ".result"))
        assert v["status"] == "measured"
        # Raw terrain diagnostics survive even where a site cannot be promoted.
        v["terrain_class"] = v.pop("assessment")
        v["assessment"] = (
            "boundary_review"
            if v["boundary_review"]
            else "disconnected" if v["disconnected"] else v["terrain_class"]
        )
        v["travel_km"] = travel[k]
        v["grid"] = "NV"
        v["floor_m"] = read(W / "floors")[A]["floor_m"]
        rows[k] = v
    for k in keys[C]:
        rows[k] = dict(status="no_R0_floor", reason=read(W / "floors")[C]["reason"], travel_km=travel[k])
    return dict(
        layouts=rows,
        parents=keys,
        overlaps={k: v[0]["overlap"] for k, v in land.items()},
        counts={
            uid: dict(Counter(rows[k].get("assessment", rows[k]["status"]) for k in batch))
            for uid, batch in keys.items()
        },
    )


def mt_sources(k):
    base = W / "survey"
    out = {}
    for stem in ["dem", "lpc"]:
        name = stem + k + "c"
        data = read(base / name)
        out[stem] = dict(
            query=read(base / (name + ".meta")),
            total=data["total"],
            products=[r["title"] for r in data["items"]],
        )
    out["msl"] = dict(
        query=read(base / ("tile" + k + ".meta")),
        tiles=[
            {a: f["attributes"][a] for a in ("Tile_ID", "ProjName", "AcquisitionDate")}
            for f in read(base / ("tile" + k))["features"]
        ],
        inventory=read(base / ("projects" + k + ".meta")),
        projects=[f["attributes"] for f in read(base / ("projects" + k))["features"]],
    )
    return out


def budgets():
    out = {}
    for name in ["survey", "native", "montana"]:
        rows = [list(map(int, l.split())) for l in (W / name / "charges").read_text().splitlines()]
        total = sum(t for t, _ in rows)
        assert total == int((W / name / "meter").read_text()) <= 2**31
        out[name] = dict(
            bytes_reserved=total,
            limit=2**31,
            start=rows[0][1],
            minimum_at_transfer=min(v for _, v in rows),
            guard=5 * 2**30,
        )
    return out


def line(r):
    if r["status"] == "pending":
        return r["reason"] + " · " + r["host"]
    misses = [
        f"{key} short by {-gate['margin']} m"
        for key, gate in r["gates"].items()
        if key in ("floor", "vertical", "intermediate") and gate["pass"] is False
    ]
    hits = lambda key: str(r[key]["steep_hits"]) if r[key] else "no route"
    return (
        f"{r['vertical_m']} m above floor · {r['return_m']} m return · {r['days']} days · {r['road_m']} m to mapped road. "
        f"Over 35° on {r['steep_pct']}% of the footprint, longest run {r['steep_max_run_m']} m. "
        f"Steep cells touched by cat / descent: {hits('cat')} / {hits('descent')}. "
        + (". ".join(misses).replace("intermediate short", "Return short") + ". " if misses else "")
        + (
            "Higher steep ground within 100 m of return. Terrain exposure only."
            if r["upslope_steep_within_100m"]
            else ""
        )
    )


def publish():
    e.guard()
    OUT.mkdir(exist_ok=True)
    d = nv_results()
    top = {uid: read(W / (uid[4:6] + ".top")) for uid in mt_rows()}
    d.update(top=top, scope_pin=PIN, floors=stations())
    save(OUT / "results.json", d)
    proofs = [read(p) for folder in ["native", "montana"] for p in sorted((W / folder).glob("*.proof"))]
    assert len(proofs) == 10
    for t in proofs:
        assert t["native"] == t["local"]
        t["max_pixel_difference_m"] = 0
        t["control"] = (
            "published COG used directly"
            if t.get("cog")
            else "native vs lossless conversion; no other same-project published COG in window"
        )
    save(
        OUT / "sources.json",
        dict(
            date="2026-12-30",
            tiles=proofs,
            grids={k: read(W / (k + ".info")) for k in ("NV", "28", "32")},
            montana={k: mt_sources(k) for k in QUADS},
            nevada=read(W / "survey/tnm.meta"),
            public=read(W / "survey/mask0.meta"),
            roads="TIGER 2025 Elko County S1100/S1200/S1400",
            meter=budgets(),
            free_at_publish=e.guard(),
        ),
    )
    path = ROOT / "docs/snowrecon_us/lidar-ept.json"
    ui = read(path)
    pair = d["layouts"]["7070007+7080091"]
    ui[A] = [
        f"Native 1 m · All {len(d['parents'][A])} layouts measured at one site. {d['counts'][A]['pass']} clear terrain gates, {d['counts'][A]['fail']} fail and {d['counts'][A]['boundary_review']} require boundary review. Published tier unchanged.",
        line(pair),
        "7070007 + 7080091 · PAD-US strips excluded. Common ownership and winter access unknown.",
    ]
    ui[B] = [
        "Elko 1 m · 30 overlapping layouts measured. 2 clear terrain gates, 11 fail and 17 require boundary review.",
        "The original pair with either 7080092 or 7080117 reaches a mapped road. These are alternatives at one site. Common ownership and winter access unknown.",
        line(d["layouts"]["7070007+7080091+7080092"]),
    ]
    ui[C] = [
        "R0 floor unavailable for all 16 layouts. Four of six GHCN SNOTEL matches within 60 km have sufficient snow history. No shadow floor used."
    ]
    for uid, r in top.items():
        ui[uid] = [
            "Montana State Library · native lidar · "
            + r.get("assessment", "pending")
            + " · diagnostic only",
            line(r),
        ]
    save(path, ui)


def trim_verified(k):
    """Retain a bounded local chip after verifying every full-resolution pixel."""
    from rasterio.warp import transform_bounds

    uid, r = next((uid, r) for uid, r in mt_rows().items() if uid[4:6] == k)
    epsg, p, _ = n.audit.route.project(r)
    for proof in (W / "montana").glob(k + "*.proof"):
        info = read(proof)
        assert info["native"] == info["local"]
        src = proof.with_suffix(".cog.tif")
        chip = proof.with_suffix(".chip.tif")
        if not src.exists():
            continue
        with rio.open(src) as d:
            bounds = transform_bounds(epsg, d.crs, *p.buffer(220).bounds)
            w = (
                rio.windows.from_bounds(*bounds, d.transform)
                .intersection(rio.windows.Window(0, 0, d.width, d.height))
                .round_offsets()
                .round_lengths()
            )
            a = d.read(1, window=w)
            with rio.open(
                chip,
                "w",
                driver="GTiff",
                height=w.height,
                width=w.width,
                crs=d.crs,
                transform=d.window_transform(w),
                nodata=d.nodata,
                dtype=d.dtypes[0],
                count=1,
                compress="DEFLATE",
            ) as out:
                out.write(a, 1)
        with rio.open(chip) as d:
            assert np.array_equal(a, d.read(1))
        src.unlink()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["survey", "native", "montana", "measure", "publish"])
    stage = parser.parse_args().stage
    if stage == "survey":
        geometry()
        catalog()
        floors()
        clip()
        montana()
        mt_retry()
        quads()
    elif stage == "native":
        native()
        nvgrid()
    elif stage == "montana":
        for k in QUADS:
            mt_native(k)
            trim_verified(k)
            mt_measure(k)
    elif stage == "measure":
        measure()
    else:
        publish()
