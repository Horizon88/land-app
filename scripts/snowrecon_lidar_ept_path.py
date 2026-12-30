"""Public lidar source audit and paired controls. No owner data or tier writes."""

import hashlib, json, shutil, subprocess, threading, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
PIN = "071690aa33323e965c52dae73ae310289f3aa0b9"
WORK = Path(os.getenv("EPT_WORK", "/tmp/ept39"))
OUT = ROOT / "data/snowrecon_us_lidar_ept"
S3 = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/"
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"
PORTALS = {
    "aws": S3 + "resources.geojson",
    "aws2": "https://usgs-lidar-public.s3.amazonaws.com/resources.geojson",
    "index": "https://raw.githubusercontent.com/hobuinc/usgs-lidar/master/boundaries/resources.geojson",
    "mt": "https://msl.mt.gov/geoinfo/mtgeospatial_data/mtlidar/",
    "mt2": "https://lidar.mt.gov/",
    "id": "https://www.idaholidar.org/",
    "ut": "https://gis.utah.gov/products/sgid/elevation/lidar/",
    "ut2": "https://raster.utah.gov/",
    "nv": "https://nbmg.unr.edu/",
    "wa": "https://lidarportal.dnr.wa.gov/query",
}


def pinned(name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_lidar_complete/" + name + ".json"], cwd=ROOT
        )
    )


def boxes():
    d = {
        k[4:6]: v["search"]["catalog"]["query"]["bbox"]
        for k, v in pinned("alternatives")["parents"].items()
        if "search" in v
    }
    d.update(
        {
            k[4:6]: v["catalog"]["primary"]["query"]["bbox"]
            for k, v in pinned("rule6").items()
            if v["status"] == "pending"
        }
    )
    return d


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


lock = threading.Lock()
client = threading.local()


def charge(n):
    import fcntl

    with lock, (WORK / "lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        free = guard()
        meter = WORK / "meter"
        used = int(meter.read_text()) if meter.exists() else 0
        if used + n > 2**31:
            raise RuntimeError("meter guard")
        meter.write_text(str(used + n))
        with (WORK / "charges").open("a") as f:
            f.write(f"{n} {free}\n")


def get(key, url, params=None, limit=8000000, headers=None):
    guard()
    path = WORK / key
    log = WORK / (key + ".meta")
    if log.exists():
        return json.loads(log.read_text())
    rec = dict(url=url, params=params)
    try:
        if not hasattr(client, "session"):
            client.session = requests.Session()
        with client.session.get(
            url, params=params, headers=headers, stream=True, timeout=8 if ".laz" in url else 45
        ) as r:
            rec.update(http=r.status_code)
            data = bytearray()
            for chunk in r.iter_content(65536):
                charge(len(chunk))
                data.extend(chunk)
                if len(data) > limit:
                    rec["truncated"] = True
                    break
            rec.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
            path.write_bytes(data)
    except requests.RequestException as exc:
        rec["error"] = type(exc).__name__
    log.write_text(json.dumps(rec))
    print(key, rec.get("http", rec.get("error")), rec.get("size"), flush=True)
    return rec


def inventory():
    WORK.mkdir(exist_ok=True, parents=True)
    json.loads((ROOT / "data/snowrecon_us_lidar_claims.json").read_text())
    with ThreadPoolExecutor(6) as pool:
        jobs = [
            pool.submit(get, k, u, limit=100000000 if k.startswith("aws") or k == "index" else 2000000)
            for k, u in PORTALS.items()
        ]
        jobs.extend(
            pool.submit(
                get,
                "lpc" + k,
                TNM,
                dict(bbox=v, datasets="Lidar Point Cloud (LPC)", max=500, outputFormat="JSON"),
            )
            for k, v in boxes().items()
        )
        for j in jobs:
            j.result()


def projects():
    from shapely.geometry import shape, box

    features = json.loads((WORK / "index").read_bytes())["features"]
    return {
        k: [
            f["properties"]["name"]
            for f in features
            if shape(f["geometry"]).intersects(box(*map(float, v.split(","))))
        ]
        for k, v in boxes().items()
    }


def follow():
    jobs = {
        "msl": ("https://montanalidar.mt.gov/",),
        "mslftp": ("https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/",),
        "ugrc": ("https://raster.utah.gov/assets/index-C_zM6OfG.js",),
        "ilc": ("https://www.idaholidar.org/existing-lidar-data/",),
        "nbmg": ("https://data.nbmg.unr.edu/Public/LiDAR/",),
    }
    for k in ("Montana", "Nevada"):
        jobs[k] = (
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=k + " lidar inventory", num=60, f="json"),
        )
    for k in boxes():
        if not (WORK / ("lpc" + k)).exists():
            jobs["retry" + k] = (TNM, json.loads((WORK / ("lpc" + k + ".meta")).read_bytes())["params"])
    for names in projects().values():
        for name in names:
            if Path(name).name != name or name in (".", ".."):
                raise ValueError("invalid project")
            jobs[name] = (S3 + name + "/ept.json",)
    with ThreadPoolExecutor(6) as pool:
        for f in [pool.submit(get, k, *v, limit=15000000) for k, v in jobs.items()]:
            f.result()


MT = "https://utility.arcgis.com/usrsvcs/servers/d6a585cb115b48f8a8449a1592909428/rest/services/GEOINFO/LidarInventory/MapServer/2"
UT = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Lidar/FeatureServer/0"


def state():
    jobs = {
        "mtprojects": (json.loads((WORK / "mslftp.meta").read_bytes())["url"] + "Projects/",),
        "nvdata": ("https://data.nbmg.unr.edu/Public/",),
    }
    for k in ("28", "32", "UT"):
        url = UT if k == "UT" else MT
        jobs["state" + k] = (
            url + "/query",
            dict(
                geometry=boxes()[k],
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields=(
                    "TILE,PATH,EXT,TILE_INDEX"
                    if k == "UT"
                    else "ProjectName,ProjectDownload,CollectionStatus"
                ),
                f="json",
            ),
        )
    for k in ["28", "NV"]:
        jobs["tnm" + k] = (
            TNM,
            dict(
                bbox=",".join(str(round(float(x), 5)) for x in boxes()[k].split(",")),
                datasets="Lidar Point Cloud (LPC)",
                max=100,
            ),
        )
    for prefix in ["MT_DNRC", "MT_", "NV_USFS", "UT_Northern"]:
        jobs["bucket" + prefix] = (
            "https://usgs-lidar-public.s3.amazonaws.com/",
            {"list-type": 2, "prefix": prefix, "delimiter": "/"},
        )
    with ThreadPoolExecutor(6) as pool:
        for f in [pool.submit(get, k, *v) for k, v in jobs.items()]:
            f.result()


def controls():
    return [
        r
        for r in json.loads((ROOT / "data/snowrecon_us_lidar_fsedge_ut.json").read_bytes())["rows"]
        if all(t["cog"] and "FlamingGorge" in t["url"] for t in r["source"]["tiles"])
    ]


def pipeline(url, bounds, dest, epsg=32612):
    from pyproj import Transformer

    a, b, c, d = bounds
    x, y, u, v = Transformer.from_crs(epsg, 3857, always_xy=True).transform_bounds(
        a - 5, b - 5, c + 5, d + 5
    )
    return [
        dict(type="readers.ept", filename=url, bounds=f"([{x},{u}],[{y},{v}])", threads=6),
        dict(type="filters.expression", expression="Classification == 2"),
        dict(type="filters.reprojection", out_srs=f"EPSG:{epsg}"),
        dict(
            type="writers.gdal",
            resolution=1,
            output_type="idw",
            radius=2.0,
            filename=str(dest),
            origin_x=a,
            origin_y=b,
            width=c - a,
            height=d - b,
            nodata=-9999,
            data_type="float32",
            gdalopts="COMPRESS=DEFLATE",
        ),
    ]


def dtm(project, bounds, dest):
    from pyproj import Transformer

    folder = WORK / (project + ".cache")
    for sub in ("ept-hierarchy", "ept-data"):
        (folder / sub).mkdir(exist_ok=True, parents=True)

    def fetch(path):
        local = folder / path
        if local.exists():
            return local
        for i in range(8):
            k = project + "_" + path.replace("/", "_") + str(i)
            host = S3 if i % 2 == 0 else "https://usgs-lidar-public.s3.amazonaws.com/"
            rec = get(k, host + project + "/" + path)
            if rec.get("http") == 200 and not rec.get("error") and not rec.get("truncated"):
                os.link(WORK / k, local)
                return local
        raise RuntimeError("unavailable EPT node " + path)

    url = fetch("ept.json")
    x, y, _, u, v, _ = json.loads(url.read_bytes())["bounds"]
    a, b, c, d = bounds
    region = sh.box(
        *Transformer.from_crs(32612, 3857, always_xy=True).transform_bounds(a - 5, b - 5, c + 5, d + 5)
    )
    nodes = set()
    queue = {"0-0-0-0"}
    with ThreadPoolExecutor(12) as pool:
        while queue:
            todo = sorted(queue)
            queue.clear()
            for file in pool.map(fetch, ["ept-hierarchy/" + node + ".json" for node in todo]):
                for node, n in json.loads(file.read_bytes()).items():
                    level, i, j, _ = map(int, node.split("-"))
                    s = (u - x) / 2**level
                    if region.intersects(sh.box(x + i * s, y + j * s, x + (i + 1) * s, y + (j + 1) * s)):
                        (queue if n < 0 else nodes).add(node)
        print("bounded EPT nodes", len(nodes), flush=True)
        list(pool.map(fetch, ["ept-data/" + node + ".laz" for node in sorted(nodes)]))
    cfg = pipeline(str(url), bounds, dest)
    subprocess.run(
        [os.getenv("PDAL", "pdal"), "pipeline", "--stdin"], input=json.dumps(cfg).encode(), check=True
    )


def rebuild():
    for r in controls():
        dest = WORK / (r["id"] + ".tif")
        if not dest.exists():
            temp = dest.with_suffix(".tmp.tif")
            dtm("UT_FlamingGorge_3_2020", r["source"]["bounds"], temp)
            temp.replace(dest)


def tiles():
    from pyproj import Transformer

    jobs = {}
    for i, r in enumerate(controls()):
        bbox = Transformer.from_crs(32612, 4326, always_xy=True).transform_bounds(*r["source"]["bounds"])
        jobs["tiles" + str(i)] = (
            UT + "/query",
            dict(
                geometry=",".join(map(str, bbox)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields="TILE,PATH,EXT,TILE_INDEX",
                f="json",
            ),
        )
    for k in ["28", "32"]:
        for f in json.loads((WORK / ("state" + k)).read_bytes())["features"]:
            a = f["attributes"]
            if (a.get("ProjectDownload") or "").startswith("https:"):
                jobs[a["ProjectName"]] = (a["ProjectDownload"].rstrip("/") + "/",)
    for k in ["MT_DNRC_1_2018", "NV_USFSR4_1_D23", "NV_USFSR4_2_D23"]:
        jobs[k] = (S3 + k + "/ept.json",)
    with ThreadPoolExecutor(5) as pool:
        for f in [pool.submit(get, k, *v) for k, v in jobs.items()]:
            f.result()


def archives(i):
    return [
        a["PATH"] + a["TILE"] + a["EXT"]
        for f in json.loads((WORK / ("tiles" + str(i))).read_bytes())["features"]
        for a in [f["attributes"]]
    ]


def download():
    jobs = {u.split("/")[-1]: u for i in range(2) for u in archives(i)}
    for k in ["28", "32"]:
        for f in json.loads((WORK / ("state" + k)).read_bytes())["features"]:
            a = f["attributes"]
            if (a.get("ProjectDownload") or "").startswith("https:"):
                jobs[a["ProjectName"] + "-dem"] = a["ProjectDownload"].rstrip("/") + "/Mosaics/"
    with ThreadPoolExecutor(5) as pool:
        for f in [pool.submit(get, k, v, limit=25000000) for k, v in jobs.items()]:
            f.result()


def compare(ref, value):
    delta = {k: value[k] - ref[k] for k in ("vert_above_floor_m", "return_m")}
    same = (value["steep_max_run_m"] >= 100) == (ref["steep_max_run_m"] >= 100)
    return dict(
        delta=delta, same_steep=same, accepted=same and all(abs(v) <= 0.5 for v in delta.values())
    )


def calibrate(kind):
    import numpy as np, rasterio as rio
    from rasterio.warp import reproject, Resampling
    from rasterio.features import geometry_mask
    import snowrecon_lidar_fsedge_ut as u

    rows = []
    for i, r in enumerate(controls()):
        card = next(x for x in u.read(u.CARDS)["rows"] if x["snowrecon_id"] == r["id"])
        a, b, c, d = r["source"]["bounds"]
        t = rio.transform.from_origin(a, d, 3, 3)
        z = np.full(((d - b) // 3, (c - a) // 3), np.nan, dtype="float32")
        files = (
            [str(WORK / (r["id"] + ".tif"))]
            if kind == "ept"
            else [
                "zip://" + str(WORK / url.split("/")[-1]) + "!" + url.split("/")[-1][:-4] + ".tif"
                for url in archives(i)
            ]
        )
        for path in files:
            with rio.open(path) as src:
                assert abs(src.res[0] - 1) < 0.01
                tmp = np.empty_like(z)
                reproject(
                    src.read(1, masked=True).filled(np.nan),
                    tmp,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=t,
                    dst_crs=32612,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                    resampling=Resampling.bilinear,
                )
                np.copyto(z, tmp, where=np.isnan(z))
        z, t = u.crop(card, z, t)
        _, poly, _ = u.west.rt.project(card)
        gaps = int((geometry_mask([poly.buffer(5)], z.shape, t, invert=True) & ~np.isfinite(z)).sum())

        def pick(m):
            return {k: m[k] for k in ("vert_above_floor_m", "return_m", "steep_max_run_m")}

        ref = pick(r["metrics"])
        rec = dict(
            id=r["id"],
            cog=ref,
            gaps=gaps,
            bounds=r["source"]["bounds"],
            sha256=hashlib.sha256(z.tobytes()).hexdigest(),
            accepted=False,
        )
        if not gaps:
            v = pick(u.west.prior.measure(card, z, t))
            rec.update(observed=v, **compare(ref, v))
        rows.append(rec)
        print(rec, flush=True)
    (WORK / (kind + ".result")).write_text(json.dumps(rows))


def attrs(k):
    return [f["attributes"] for f in json.loads((WORK / ("state" + k)).read_bytes())["features"]]


def utah():
    return next(
        v["alternatives"]
        for k, v in pinned("alternatives")["parents"].items()
        if k.startswith("OBW-UT") and "search" in v
    )


def prepare():
    import snowrecon_neighbour_evidence as n
    from unittest.mock import patch
    import snowrecon_sale_title as title
    from shapely.ops import transform

    n.WORK = WORK / "geo"
    lots = sorted({k for x in utah() for k in x["lots"].split("+")})
    with patch.object(
        n,
        "targets",
        return_value={
            u: sorted(set(lots) & set(v)) for u, v in n.targets().items() if set(lots) & set(v)
        },
    ), patch.object(n.audit, "reserve", charge):
        n.footprints()
    geo = n.geometries()
    assert set(geo) == set(lots)
    area = sh.union_all(list(geo.values()))
    fwd = n.w.projector(area.centroid.x)[0]
    charge(16000000)
    resp = title.query(
        n.WORK, n.ob.mt.west.PAD, "OBJECTID", area.bounds, "Own_Type <> 'PVT' OR Own_Type IS NULL"
    )
    assert "features" in resp and not resp.get("exceededTransferLimit")
    mask = sh.union_all([g.intersection(area.envelope) for g, _ in title.features(resp)])
    land = {}
    for k, g in geo.items():
        cut = g.intersection(mask)
        land[k] = dict(
            geometry=sh.geometry.mapping(g.difference(mask)),
            overlap=n.ob.overlap(transform(fwd, g), transform(fwd, cut)) if cut.area else None,
        )
    n.save(WORK / "private", land)
    print(area.bounds, n.w.CACHE, n.roads(area, area.centroid.x) is not None)


def state_dem():
    assert accepted(load("ugrc.result"))
    with ThreadPoolExecutor(5) as pool:
        for f in [
            pool.submit(get, a["TILE"] + ".zip", a["PATH"] + a["TILE"] + a["EXT"], limit=25000000)
            for a in attrs("UT")
        ]:
            f.result()


def accepted(pair):
    return len({r["id"] for r in pair}) >= 2 and all(r["accepted"] for r in pair)


def mosaic():
    import numpy as np, rasterio as rio
    from rasterio.warp import reproject, Resampling, transform_bounds
    from math import floor, ceil

    assert accepted(json.loads((WORK / "ugrc.result").read_bytes()))
    a, b, c, d = transform_bounds(4326, 32612, *map(float, boxes()["UT"].split(",")))
    a, b, c, d = floor(a / 3) * 3, floor(b / 3) * 3, ceil(c / 3) * 3, ceil(d / 3) * 3
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.full(((d - b) // 3, (c - a) // 3), np.nan, dtype="float32")
    for r in attrs("UT"):
        name = r["TILE"]
        with rio.open(f"zip://{WORK}/{name}.zip!{name}.tif") as src:
            assert src.res == (1, 1)
            tmp = np.empty_like(z)
            reproject(
                src.read(1, masked=True).filled(np.nan),
                tmp,
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=32612,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            np.copyto(z, tmp, where=np.isnan(z))
    np.save(WORK / "ugrc.npy", z)
    (WORK / "ugrc.info").write_text(
        json.dumps(dict(epsg=32612, bounds=[a, b, c, d], sha256=hashlib.sha256(z.tobytes()).hexdigest()))
    )


def roads():
    for code in ["49033", "49029"]:
        f = "tl_2025_" + code + "_roads.zip"
        get(f, "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + f)


def run_layouts(shard=0, count=1):
    import snowrecon_lidar_complete as lc
    from shapely.ops import transform

    n = lc.n
    assert accepted(n.read(WORK / "ugrc.result"))
    land = n.read(WORK / "private")
    geo = {k: sh.geometry.shape(v["geometry"]) for k, v in land.items()}
    n.county_shapes()
    n.WORK = n.w.CACHE = WORK
    area = sh.union_all(list(geo.values()))
    lines = n.roads(area, area.centroid.x)
    assert lines is not None
    fwd = n.w.projector(area.centroid.x)[0]
    for i, x in enumerate(utah()):
        path = WORK / f"layout{i}.result"
        if i % count != shard or path.exists():
            continue
        guard()
        keys = x["lots"].split("+")
        p = sh.union_all([geo[k] for k in keys])
        job = dict(n.row(x["lots"], p), floor_m=x["floor_m"], road_m=transform(fwd, p).distance(lines))
        grid = n.window(job)
        result = (
            lc.evaluate(job, grid[0])
            if grid
            else dict(status="pending", reason="Incomplete UGRC coverage over footprint plus 5 m")
        )
        if result["status"] == "measured":
            result["boundary_review"] = any(
                land[k]["overlap"] and land[k]["overlap"]["status"] == "boundary_review" for k in keys
            )
        n.save(path, result)
        print(i, result.get("assessment"), flush=True)


def detail():
    import re

    for k in ["28", "32"]:
        args = json.loads((WORK / ("state" + k + ".meta")).read_bytes())["params"]
        args.update(
            returnGeometry="true", outFields="ProjectName,CollectionStatus", outSR=4326, f="geojson"
        )
        get("coverage" + k, MT + "/query", args, limit=30000000)
        for a in attrs(k):
            name = a["ProjectName"] + "-dem"
            if not (WORK / name).exists():
                continue
            size, path = re.search(
                r'(\d+) <A HREF="([^"]+)">HFDEM.zip', (WORK / name).read_text()
            ).groups()
            get(
                "range" + name,
                "https://ftpgeoinfo.msl.mt.gov" + path,
                headers={"Range": "bytes=-1024"},
                limit=65536,
            )
    get("nvgeo", "https://gis.nv.gov/")
    get(
        "nvsearch",
        "https://www.arcgis.com/sharing/rest/search",
        dict(q="Nevada lidar elevation", num=100, f="json"),
    )


def load(k):
    return json.loads((WORK / k).read_bytes())


def proof(k):
    return load(k + ".meta")


def state_coverage(uid):
    card = next(
        v
        for v in json.loads((ROOT / "docs/snowrecon_us/fs-edge/mt.json").read_bytes())["rows"]
        if v["snowrecon_id"] == uid
    )
    poly = sh.geometry.shape(card["geometry"])
    records = []
    for f in load("coverage" + uid[4:6])["features"]:
        p = f["properties"]
        g = sh.make_valid(sh.geometry.shape(f["geometry"]))
        info = dict(
            project=p["ProjectName"],
            collection=p["CollectionStatus"],
            covers_lot=bool(g.covers(poly)),
            intersects=bool(g.intersects(poly)),
        )
        name = p["ProjectName"] + "-dem"
        if (WORK / name).exists():
            import re

            info.update(
                archive_bytes=int(
                    re.search(r'(\d+) <A HREF="[^"]+">HFDEM.zip', (WORK / name).read_text()).group(1)
                ),
                range_probe=proof("range" + name),
            )
        records.append(info)
    return dict(lots=card["lots"], inventory=proof("coverage" + uid[4:6]), projects=records)


def save(path, obj):
    path.write_text(json.dumps(obj, allow_nan=False, separators=(",", ":")) + "\n")


def summary(r):
    return f"{r['vertical_m']} m above floor, {r['return_m']} m return, {r['road_m']} m to road, {r['days']} days"


def publish():
    guard()
    from collections import Counter

    OUT.mkdir(exist_ok=True)
    groups = {}
    lines = {}
    d = pinned("alternatives")
    ept = projects()
    sites = {}
    for uid, g in d["parents"].items():
        if "search" not in g:
            continue
        st = uid[4:6]
        rows = []
        for i, x in enumerate(g["alternatives"]):
            assert x["result"]["status"] == "pending"
            y = dict(x)
            if st == "UT":
                y.update(result=load(f"layout{i}.result"), source="UGRC")
            else:
                y.update(
                    result=dict(
                        status="pending",
                        reason="No pair of independent same-project COG controls for East Central or Upper Humboldt. No eligible NBMG DEM verified.",
                    )
                )
            rows.append(y)
        groups[uid] = dict(alternatives=rows, public_overlaps=g["public_overlaps"])
        sites[uid] = dict(
            bbox=boxes()[st],
            ept=ept[st],
            state="UGRC" if st == "UT" else "NBMG",
            catalog=g["search"]["catalog"],
        )
        if st == "UT":
            groups[uid]["public_overlaps"] = {k: v["overlap"] for k, v in load("private").items()}
            counts = Counter(x["result"]["assessment"] for x in rows)
            print(counts)

            def pair(lots):
                return summary(next(r["result"] for r in rows if r["lots"] == lots))

            lines[uid] = [
                f"Utah 1 m lidar · {len(rows)} layouts at this site. {counts['pass']} clear terrain gates, {counts['steep terrain review']} need steep terrain review, {counts['fail']} fail. No new site or ownership claim.",
                "Original pair 12-21-000-0002 + 12-21-000-0003 · "
                + pair("12-21-000-0002+12-21-000-0003")
                + ".",
                "Road alternative 12-21-000-0003 + 12-22-000-0001 · "
                + pair("12-21-000-0003+12-22-000-0001")
                + ". Both routes avoid steep cells. Common ownership and winter access unknown.",
            ]
        else:
            lines[uid] = [
                "257 adjoining layouts still pending. East Central and Upper Humboldt point clouds lack two matching 1 m controls per project."
            ]
    top = {}
    for uid, r in pinned("rule6").items():
        if r["status"] != "pending":
            continue
        k = uid[4:6]
        sites[uid] = dict(bbox=boxes()[k], ept=ept[k], state="MSL", **state_coverage(uid))
        reason = (
            "Montana inventory "
            + ("covers lot" if k == "28" else "shows partial projects")
            + ". No paired project COG controls or matching EPT footprint. State DEM archives exceed the 2 GiB budget."
        )
        top[uid] = dict(status="pending", reason=reason)
        lines[uid] = ["1 m lidar pending · " + reason]
    results = [x["result"] for g in groups.values() for x in g["alternatives"]]
    assert len(results) == 318 and len(top) == 2 and accepted(load("ugrc.result"))
    save(
        OUT / "layouts.json",
        dict(
            pin=PIN,
            before_pending=len(results),
            after_pending=sum(x["status"] == "pending" for x in results),
            parents=groups,
            top=top,
        ),
    )
    save(ROOT / "docs/snowrecon_us/lidar-ept.json", lines)
    checks = {}
    for k in ["ept", "ugrc"]:
        rows = load(k + ".result")
        assert len(rows) == 2
        checks[k] = dict(
            project="UT_FEMA_FS_FlamingGorge_2020_B20", accepted=accepted(rows), controls=rows
        )
    checks.update(
        {
            s: dict(accepted=False, reason=reason)
            for s, reason in {
                "MSL": "No paired project COG controls. Range headers only on oversized archives.",
                "NBMG": "No matching anonymous DEM verified.",
                "ILC": "Out of scope. Benewah measured in #405.",
                "WA DNR": "Single HTTP 403 recheck. No Washington targets.",
                "NV_EastCentral_5_D21": "No independent pair. NV-ELKO-7070007-7080091 uses a mixed COG window.",
                "USGS_LPC_NV_UpperHumboldt_2016_LAS_2018": "No paired COG controls. Non-COG in #406/#416.",
                "USGS_LPC_UT_Northern_QL2_2018_LAS_2019": "No paired COG controls. UGRC Flaming Gorge used instead.",
            }.items()
        }
    )
    save(
        OUT / "sources.json",
        dict(
            sites=sites,
            equivalence=checks,
            previous_image_server=d["equivalence"],
            portals={
                k: proof(k)
                for k in [
                    "index",
                    "aws",
                    "aws2",
                    "tnm28",
                    "lpc32",
                    "tnmNV",
                    "lpcUT",
                    "mslftp",
                    "ilc",
                    "wa",
                    "nv",
                    "nbmg",
                    "nvdata",
                    "nvgeo",
                    "nvsearch",
                    "ut",
                    "stateUT",
                    "tiles0",
                    "tiles1",
                    "MT_DNRC_1_2018",
                    "NV_USFSR4_1_D23",
                    "NV_USFSR4_2_D23",
                ]
            },
            projects={k: proof(k) for values in ept.values() for k in values},
            grid=load("ugrc.info"),
            inputs=[proof(p.name) for p in sorted(WORK.glob("*.zip"))],
        ),
    )
    charges = [list(map(int, line.split())) for line in (WORK / "charges").read_text().splitlines()]
    total = sum(n for n, _ in charges)
    assert total <= 2**31
    save(
        OUT / "meter.json",
        dict(
            start=charges[0][1],
            minimum=min(x for _, x in charges),
            end=guard(),
            reserved_bytes=total,
            limit=2**31,
            guard=5 * 2**30,
        ),
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["sources", "controls", "measure", "publish"])
    stage = parser.parse_args().stage
    if stage == "sources":
        inventory()
        follow()
        state()
        tiles()
        detail()
    elif stage == "controls":
        rebuild()
        calibrate("ept")
        download()
        calibrate("ugrc")
    elif stage == "measure":
        prepare()
        roads()
        state_dem()
        mosaic()
        run_layouts()
    else:
        publish()
