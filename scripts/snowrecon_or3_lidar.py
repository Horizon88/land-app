"""Native Pole Creek follow-up and final Jefferson and Nevada source checks."""

import os, json, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import requests
import snowrecon_nv_mt_lidar_floor as f
from snowrecon_nv_mt_lidar_floor import e, n, us, sh, rio, np, read, save, ROOT, transform

W = Path(os.getenv("OR41_WORK", "/tmp/or41"))

OUT = ROOT / "data/snowrecon_us_or3_lidar"
OR = "WEC-41017-1710000000103"
OB = "OBW-OR-7806973CAEF2CAD3"
MT = "FSE-28-MT-BC5A753D7453A623"
URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/OR_PoleCreek_2013/TIFF/USGS_one_meter_x61y489_OR_PoleCreek_2013.tif"
lock = Lock()


def request(url, start, end):
    for i in range(4):
        rec = dict(url=url, first=start, last=end, attempt=i + 1, bytes=0)
        try:
            e.guard()
            with requests.get(
                url, headers={"Range": f"bytes={start}-{end}"}, stream=True, timeout=60
            ) as r:
                rec["http"] = r.status_code
                buf = bytearray()
                for part in r.iter_content(65536):
                    e.charge(len(part))
                    rec["bytes"] += len(part)
                    buf.extend(part)
                    if len(buf) > end - start + 1:
                        break
                if (
                    r.status_code == 206
                    and len(buf) == end - start + 1
                    and r.headers["Content-Range"].startswith(f"bytes {start}-{end}/")
                ):
                    return buf, int(r.headers["Content-Range"].split("/")[-1]), r.headers["ETag"]
        except requests.RequestException as ex:
            rec["error"] = type(ex).__name__
        finally:
            with lock, (W / "attempts").open("a") as log:
                log.write(json.dumps(rec) + "\n")
        if i < 3:
            time.sleep(2**i)
    raise RuntimeError("native range failed")


def tile(url=URL):
    name = url.rsplit("/", 1)[1]
    path = W / name
    if path.with_suffix(".proof").exists():
        return
    _, size, etag = request(url, 0, 4095)
    print(name, size, flush=True)
    if size > 2**31:
        raise ValueError(f"tile_exceeds_meter ({size})")
    if e.guard() - size * 3 < 5 * 2**30:
        raise RuntimeError("disk guard")
    path.touch()
    step = 8 * 2**20

    def fetch(start):
        flag = W / (name + str(start))
        if flag.exists():
            return
        data, total, tag = request(url, start, min(start + step, size) - 1)
        assert total == size and tag == etag
        with path.open("r+b") as out:
            out.seek(start)
            out.write(data)
        flag.touch()

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, range(0, size, step)))
    assert path.stat().st_size == size
    left, right = f.convert(path, path.with_suffix(".cog.tif"))
    save(path.with_suffix(".proof"), dict(url=url, bytes=size, etag=etag, native=left, local=right))


LOTS = "1610000001011+1710000000100+1710000000101+1710000000103+1710000000104".split("+")
TAX = "https://services1.arcgis.com/znO8Hz1SuVVohYhZ/arcgis/rest/services/Taxlots/FeatureServer/0"


def parcels():
    e.get(
        "lots",
        TAX + "/query",
        dict(
            f="geojson",
            outSR=4326,
            where="TAXLOT IN ('" + "','".join(LOTS) + "')",
            outFields="TAXLOT",
            returnGeometry="true",
        ),
    )
    features = e.load("lots")["features"]
    geo = {
        str(r["properties"]["TAXLOT"]): sh.make_valid(sh.geometry.shape(r["geometry"])) for r in features
    }
    assert len(features) == len(geo) == 5 and sorted(geo) == LOTS
    area = sh.union_all(list(geo.values()))
    bbox = ",".join(map(str, area.buffer(0.002).bounds))
    print(bbox)
    for k, v in geo.items():
        print(k, transform(n.w.projector(area.centroid.x)[0], v).bounds)
    e.get(
        "catalog",
        e.TNM,
        dict(bbox=bbox, datasets="Digital Elevation Model (DEM) 1 meter", max=500, outputFormat="JSON"),
    )
    e.get(
        "pad",
        n.ob.mt.west.PAD + "/query",
        dict(
            f="geojson",
            geometry=bbox,
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            spatialRel="esriSpatialRelIntersects",
            where="Own_Type <> 'PVT' OR Own_Type IS NULL",
            returnGeometry="true",
            outFields="OBJECTID",
        ),
        limit=30000000,
    )


def jeff():
    from pyproj import Transformer

    s = read(f.OUT / "sources.json")["grids"]["28"]
    cells = read(f.OUT / "results.json")["top"][MT]["missing_grid_indices"]
    a, b, c, d = s["bounds"]
    xy = Transformer.from_crs(s["epsg"], 4326, always_xy=True)
    box = ",".join(
        map(
            str,
            xy.transform_bounds(
                a + min(j for i, j in cells) * 3,
                d - (max(i for i, j in cells) + 1) * 3,
                a + (max(j for i, j in cells) + 1) * 3,
                d - min(i for i, j in cells) * 3,
            ),
        )
    )
    jobs = {}
    for k, ds in [("dem", "Digital Elevation Model (DEM) 1 meter"), ("lpc", "Lidar Point Cloud (LPC)")]:
        jobs[k] = (e.TNM, dict(bbox=box, datasets=ds, max=100))
    for name, service in [("mt", e.MT), ("mttiles", f.MSLT)]:
        jobs[name] = (
            service + "/query",
            dict(
                f="json",
                geometry=box,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields=(
                    "Tile_ID,ProjName,AcquisitionDate"
                    if name == "mttiles"
                    else "ProjectName,CollectionStatus,ProjectDownload"
                ),
            ),
        )
    with ThreadPoolExecutor(4) as pool:
        for j in [pool.submit(e.get, k, *args) for k, args in jobs.items()]:
            j.result()


def native():
    for r in e.load("catalog")["items"]:
        url = r["downloadURL"]
        assert "OR_PoleCreek_2013" in url
        tile(url)


def dogami():
    urls = {
        "viewer": "https://gis.dogami.oregon.gov/maps/lidarviewer/",
        "olc": "https://www.oregon.gov/dogami/lidar/pages/index.aspx",
        "olcdata": "https://pubs.oregon.gov/dogami/Lidar/",
        "services": "https://gis.dogami.oregon.gov/arcgis/rest/services?f=json",
        "gis": "https://gis.dogami.oregon.gov/arcgis/rest/services/Lidar?f=json",
        "geo": "https://www.arcgis.com/sharing/rest/search?q=DOGAMI%20lidar%20coverage&f=json&num=40",
    }
    with ThreadPoolExecutor(5) as pool:
        for j in [pool.submit(e.get, k, v) for k, v in urls.items()]:
            j.result()


DOG = "https://gis.dogami.oregon.gov/arcgis/rest/services/Lidar/"
DL = DOG + "Downloadable_Tiles/MapServer"
STATUS = DOG + "DOGAMI_Lidar_Project_Status/MapServer"
DTM = DOG + "DIGITAL_TERRAIN_MODEL_MOSAIC/ImageServer"


def dog_layers():
    with ThreadPoolExecutor(5) as pool:
        for j in [
            pool.submit(e.get, k, v, dict(f="json"))
            for k, v in [("dl", DL), ("status", STATUS), ("dtm", DTM), ("dl0", DL + "/0")]
        ]:
            j.result()


def extra():
    jobs = {
        "config": ("https://gis.dogami.oregon.gov/maps/lidarviewer/config.json",),
        "portal": (
            "https://gis.dogami.oregon.gov/portal/sharing/rest/search",
            dict(q="lidar", num=100, f="json"),
        ),
    }
    for key, url in [("dl2", DL), ("status2", STATUS), ("dtm2", DTM)]:
        jobs[key] = (url.replace("/Lidar/", "/lidar/"), dict(f="pjson"))
    with ThreadPoolExecutor(5) as pool:
        for j in [pool.submit(e.get, k, *args) for k, args in jobs.items()]:
            j.result()


def geometry():
    d = e.load("pad")
    assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
        "exceededTransferLimit"
    )
    geo = {
        str(r["properties"]["TAXLOT"]): sh.make_valid(sh.geometry.shape(r["geometry"]))
        for r in e.load("lots")["features"]
    }
    area = sh.union_all(list(geo.values()))
    mask = sh.union_all(
        [
            sh.make_valid(sh.geometry.shape(r["geometry"])).intersection(area.envelope)
            for r in d["features"]
        ]
    )
    fwd = n.w.projector(area.centroid.x)[0]
    private = {}
    for k, g in geo.items():
        # Densify before projection so long straight edges remain coincident to sub-mm precision.
        p = transform(fwd, g.segmentize(0.0001))
        cut = p.intersection(
            transform(fwd, mask.intersection(g.envelope.buffer(0.0001)).segmentize(0.0001))
        )
        private[k] = dict(
            geometry=sh.geometry.mapping(g.difference(mask)),
            overlap=n.ob.overlap(p, cut) if cut.area else None,
        )
        if cut.area:
            r = private[k]["overlap"]
            r["bounds_utm10"] = r.pop("bounds_utm12")
    save(W / "private", private)


def grid():
    f.W = W
    g = {k: sh.geometry.shape(v["geometry"]) for k, v in e.load("private").items()}
    files = [(p.stem, p.with_suffix(".cog.tif")) for p in sorted(W.glob("*.proof"))]
    f.mosaic("OR", sh.union_all(list(g.values())), files)


def find_dog():
    params = dict(
        f="json",
        geometry=e.proof("catalog")["params"]["bbox"],
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        returnGeometry="false",
        outFields="*",
        where="1=1",
    )
    with ThreadPoolExecutor(5) as pool:
        for j in [
            pool.submit(e.get, k, url.replace("/Lidar/", "/lidar/") + "/query", params)
            for k, url in [
                ("download", DL + "/0"),
                ("completed", STATUS + "/1"),
                ("other", STATUS + "/2"),
                ("terrain", DTM),
            ]
        ]:
            j.result()


CONTROL = "R2-OR-10S43E02300"


def baker():
    return next(
        r["lidar"]
        for r in read(ROOT / "data/snowrecon_us_evidence_gaps.json")["sites"]
        if r["id"] == CONTROL
    )


def dog_probe():
    from rasterio.warp import transform_bounds
    import math

    endpoint = DTM.replace("/Lidar/", "/lidar/")
    jobs = {}
    for key, src in [
        ("Baker", baker()["source"]),
        ("Deschutes", read(ROOT / "data/snowrecon_us_or_blocks_lidar.json")["records"][OB]["dem"]),
    ]:
        a, b, c, d = transform_bounds(src["epsg"], 6557, *src["bounds"])
        x, y = math.floor(a / 3) * 3, math.floor(b / 3) * 3
        w, h = math.ceil((c - x) / 3), math.ceil((d - y) / 3)
        bbox = ",".join(map(str, [x, y, x + w * 3, y + h * 3]))
        jobs[key + "query"] = (
            endpoint + "/query",
            dict(
                f="json",
                where="Category = 1",
                outFields="Name,ZOrder",
                geometry=bbox,
                inSR=6557,
                geometryType="esriGeometryEnvelope",
                returnGeometry="false",
                spatialRel="esriSpatialRelIntersects",
            ),
        )
        jobs[key + "dem"] = (
            endpoint + "/exportImage",
            dict(
                bbox=bbox,
                bboxSR=6557,
                imageSR=6557,
                format="tiff",
                pixelType="F32",
                size=f"{w},{h}",
                compression="LZ77",
                f="image",
            ),
        )
    with ThreadPoolExecutor(4) as pool:
        for job in [pool.submit(e.get, k, *v, limit=25000000) for k, v in jobs.items()]:
            job.result()


PUBLIC = ROOT / "docs/snowrecon_us"


def calibration():
    from rasterio.warp import reproject, Resampling
    import snowrecon_lidar_idwanv as prior

    ref = baker()
    row = next(r for r in read(PUBLIC / "r2-shadow/or.json")["rows"] if r["snowrecon_id"] == CONTROL)
    src = ref["source"]
    a, b, c, d = src["bounds"]
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.empty(((d - b) // 3, (c - a) // 3), dtype="float32")
    with rio.open(W / "Bakerdem") as dem:
        assert dem.crs.to_epsg() == 6557 and dem.res == (3, 3)
        reproject(
            dem.read(1, masked=True).filled(np.nan) * 0.3048,
            z,
            src_transform=dem.transform,
            src_crs=dem.crs,
            dst_transform=t,
            dst_crs=src["epsg"],
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    assert np.isfinite(z).all()
    val = prior.measure(row, z.astype(float), t)
    keys = ["vert_above_floor_m", "return_m", "steep_max_run_m"]
    return dict(
        id=CONTROL,
        cog={k: ref["metrics"][k] for k in keys},
        dogami={k: val[k] for k in keys},
        **e.compare(ref["metrics"], val),
    )


def best(layouts):
    # Evaluate each footprint independently. An unmeasured or steep extension cannot replace a pass.
    clear = [k for k, v in layouts.items() if v.get("assessment") == "pass" and v["both_clear"]]
    return min(clear, key=lambda k: (k.count("+"), k), default=None)


def oregon(attempts, controls):
    from itertools import combinations
    from collections import Counter
    from rasterio.features import geometry_mask
    import snowrecon_or_blocks_lidar as old

    cluster = next(
        c for c in old.ledger("OR")["clusters"] if c["key"] == old.layouts("OR")[OB]["cluster"]
    )
    adjacent = {i: cluster["lots"][i]["neighbours"] for i in LOTS}
    private = e.load("private")
    grid = e.load("OR.info")
    a, b, c, d = grid["bounds"]
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.load(W / "OR.npy", mmap_mode="r")
    valid = np.isfinite(z)
    masks = {}
    for k, v in private.items():
        g = sh.geometry.shape(v["geometry"])
        p = transform(n.w.projector(g.centroid.x)[0], g).buffer(5)
        assert sh.box(a, b, c, d).contains(p)
        masks[k] = geometry_mask([p], z.shape, t, invert=True)
    codes = Counter(x.get("http", x.get("error")) for x in attempts)
    http = ", ".join(f"HTTP {k} × {v}" for k, v in codes.items())
    assert not e.accepted(controls)
    rows = {}
    excluded = {}
    for size in range(1, 6):
        for group in combinations(LOTS, size):
            key = "+".join(group)
            seen = {group[0]}
            for _ in group:
                seen |= set(group) & set().union(*(adjacent[i] for i in seen))
            if len(seen) != size:
                excluded[key] = "Disconnected in the Oregon adjoining-lot ledger"
                continue
            required = np.logical_or.reduce([masks[i] for i in group])
            count = int(required.sum())
            missing = int((required & ~valid).sum())
            assert missing > 0
            reason = f"no_1m_source (3DEP PoleCreek: {http} range requests; {missing}/{count} required cells missing; DOGAMI: only {len(controls)} of 2 independent Oregon COG control sites available)"
            rows[key] = dict(status="no_1m_source", reason=reason, required=count, missing=missing)
    cards = {
        r["snowrecon_id"]: "+".join(sorted(r["parcel"].split(" + ")))
        for r in read(PUBLIC / "warners-east-cascades/index.json")["rows"]
        if set(r["parcel"].split(" + ")) <= set(LOTS)
    }
    record = read(ROOT / "data/snowrecon_us_or_blocks_lidar.json")["records"][OB]
    cards[OB] = "+".join(sorted(record["lots"]))
    assert record["floor_m"] == 1392.8977991218237 and len(cards) == 7
    return dict(
        adjacent=adjacent,
        overlaps={k: v["overlap"] for k, v in private.items()},
        floor_m=record["floor_m"],
        cards=cards,
        layouts=rows,
        excluded=excluded,
        best_clear=best(rows),
        grid=grid,
    )


def nevada():
    prior = read(f.OUT / "results.json")
    fit = prior["floors"][f.C]
    assert (us.sl.CACHE / "awdb-stations").is_file()
    pos = fit["lat"], fit["lon"]
    stations = {}
    for r in us.sl.snotel_sites():
        km = us.sl.distance(pos, (r["latitude"], r["longitude"]))
        if km <= 60:
            stations[r["stationTriplet"]] = km
    blocked = sorted(set(stations) - set(us.inventory()))
    assert set(stations) - set(blocked) == {r["id"] for r in fit["stations"] + fit["excluded"]}
    assert f.fit(*pos)["stations"] == fit["stations"] and fit["n"] == 4 and fit["floor_m"] is None
    reason = f"no_R0_floor (n={fit['n']} qualifying GHCN SNTL within 60 km; AWDB-only stations {', '.join(blocked)} location-blocked)"
    return dict(
        reason=reason,
        layouts=prior["parents"][f.C],
        stations=fit["stations"],
        excluded=fit["excluded"],
        blocked_km={k: stations[k] for k in blocked},
    )


def attrs(name, fields):
    return [{k: v for k, v in r["attributes"].items() if k in fields} for r in e.load(name)["features"]]


def publish():
    OUT.mkdir(exist_ok=True)
    controls = [calibration()]
    attempts = [json.loads(line) for line in (W / "attempts").read_text().splitlines()]
    ordata = oregon(attempts, controls)
    nv = nevada()
    mt = dict(
        reason="pending_final (14/335990 required cells missing; sources checked)",
        dem=e.load("dem")["total"],
        lpc=[r["title"] for r in e.load("lpc")["items"]],
        projects=attrs("mt", ["ProjectName"]),
        tiles=attrs("mttiles", ["Tile_ID", "AcquisitionDate", "ProjName"]),
    )
    assert (
        mt["dem"] == 0
        and all("MT_DNRCphase1_2018_C21" in p for p in mt["lpc"])
        and mt["projects"] == [{"ProjectName": "JEFFERSON_2018_JEcnty"}]
    )
    receipts = {p.stem: e.proof(p.stem) for p in sorted(W.glob("*.meta"))}
    charges, free = zip(*(map(int, r.split()) for r in (W / "charges").read_text().splitlines()))
    assert sum(charges) == int((W / "meter").read_text()) <= 2**31
    disk = dict(first=free[0], minimum_during_download=min(free), after=e.guard())
    sources = dict(
        checked_utc=time.strftime("%Y-%m-%d", time.gmtime()),
        bytes=sum(charges),
        disk_free_bytes=disk,
        tiles=[read(p) for p in sorted(W.glob("*.proof"))],
        attempts=attempts,
        requests=receipts,
        projects=attrs("completed", ["Project", "ACQ_DATES", "Vert_Units", "CELL_SIZE"]),
        mosaic={k: attrs(k + "query", ["Name", "ZOrder"]) for k in ["Baker", "Deschutes"]},
        controls=controls,
        dogami_accepted=e.accepted(controls),
    )
    save(OUT / "sources.json", sources)
    save(OUT / "results.json", dict(oregon=ordata, jefferson=mt, nevada=nv))
    path = PUBLIC / "lidar-ept.json"
    cards = read(path)
    for uid, key in ordata["cards"].items():
        r = ordata["layouts"][key]
        cards[uid] = [
            f"Deschutes · 1 m lidar pending. Pole Creek lacks {r['missing']} of {r['required']} required cells including the 5 m buffer.",
            "All 20 connected layouts lack complete coverage. Oregon’s state lidar matched one control site. Two are required. No terrain verdict from partial data.",
        ]
    cards[MT] = [
        "Jefferson · 1 m lidar pending. The 2018 survey lacks 14 of 335990 required cells.",
        "USGS and Montana State Library show no usable second survey at the gap. No interpolation.",
    ]
    cards[f.C] = [
        "R0 floor unavailable for all 16 layouts. Four of six GHCN SNOTEL matches within 60 km have sufficient snow history.",
        f"The AWDB-only station {', '.join(nv['blocked_km'])} is location-blocked. No shadow floor used.",
    ]
    save(path, cards)


if __name__ == "__main__":
    W.mkdir(exist_ok=True, parents=True)
    e.WORK = W
    e.guard()
    parcels()
    native()
    geometry()
    grid()
    dogami()
    dog_layers()
    extra()
    find_dog()
    dog_probe()
    jeff()
    publish()
