"""Pierce native coverage and WA forest corner replay."""

from snowrecon_eor123 import (
    ROOT,
    US,
    df,
    save,
    read,
    station,
    cal,
    sh,
    fs,
    transform,
    patch,
)
from snowrecon_extension119 import remove
from pyproj import Transformer
import requests, time, json, math
from collections import Counter, defaultdict
from email.utils import parsedate_to_datetime
import rasterio as rio
import numpy as np
from rasterio.features import geometry_mask

D = US / "wa124"
W = ROOT / ".west/wa124"
OLD = US / "corners104"
card = read(US / "fs-edge/wa-north.json")["rows"][0]
UID = card["snowrecon_id"]


def load(n):
    return read(D / (n + ".json"))


def out(n, v):
    save(D / (n + ".json"), v)


def delay(h, k):
    try:
        secs = float(h or 0)
    except ValueError:
        secs = parsedate_to_datetime(h).timestamp() - time.time()
    return max(120, secs) * 2**k


def fetch(url, kind, params=None, span=None):
    host = url.split("/")[2]
    for k in range(3):
        disk = load("disk")
        logs = disk["requests"]
        old = [x for x in logs if x["host"] == host]
        if (
            any(x["status"] in (401, 403, 499) for x in old)
            or len({x["kind"] for x in old if x["status"] in (429, 503)}) >= 2
        ):
            raise RuntimeError("host held")
        budget = 2**30 - sum(x["bytes"] for x in logs)
        other = (US / "wa124" if D == W else W) / "disk.json"
        if other.exists():
            budget -= sum(x["bytes"] for x in read(other)["requests"])
        row = dict(
            df(),
            host=host,
            kind=kind,
            attempt=k + 1,
            status=None,
            retry_after=None,
            bytes=0,
            span=span,
        )
        if row["free"] < 6 * 2**30 or budget < max(
            1048576, span[1] - span[0] + 1 if span else 0
        ):
            raise RuntimeError("meter")
        logs.append(row)
        headers = {
            "User-Agent": "SnowRecon/21.24 (public elevation and parcel coverage audit)"
        }
        if span:
            headers["Range"] = "bytes=%s-%s" % tuple(span)
        try:
            with requests.get(
                url,
                params=params,
                headers=headers,
                stream=True,
                allow_redirects=False,
                timeout=55,
            ) as res:
                row.update(
                    status=res.status_code, retry_after=res.headers.get("Retry-After")
                )
                if res.status_code in (429, 503) and k < 2:
                    row["wait_s"] = delay(row["retry_after"], k)
                    out("disk", disk)
                    time.sleep(row["wait_s"])
                    continue
                res.raise_for_status()
                if span:
                    assert res.status_code == 206 and res.headers[
                        "Content-Range"
                    ].startswith("bytes %s-%s/" % tuple(span))
                data = bytearray()
                for chunk in res.iter_content(65536):
                    row["bytes"] += len(chunk)
                    if row["bytes"] >= budget:
                        raise RuntimeError("meter")
                    data.extend(chunk)
                if span:
                    return int(res.headers["Content-Range"].split("/")[-1]), data
                return bytes(data) if kind.startswith("S3 ") else json.loads(data)
        finally:
            out("disk", disk)


def catalog(g, key):
    url = "https://tnmaccess.nationalmap.gov/api/v1/products"
    q = dict(
        bbox=",".join(map(str, g.bounds)),
        datasets="Digital Elevation Model (DEM) 1 meter",
        max=500,
        outputFormat="JSON",
    )
    d = fetch(url, key, q)
    assert d["total"] == len(d["items"])
    return [
        dict(
            url=v["downloadURL"], date=v.get("publicationDate"), bounds=v["boundingBox"]
        )
        for v in d["items"]
    ]


def start():
    W.mkdir()
    (W / ".lane-extension119").touch()
    out("disk", dict(start=df(), requests=[], tiles=[]))
    g = sh.geometry.shape(card["geometry"])
    try:
        products = catalog(g, "Pierce TNM")
    except requests.RequestException:
        return
    out("catalog", products)
    print(products)


def tile(v, p):
    u = v["url"]
    path = W / u.split("/")[-1]
    if not path.exists():
        size, buf = fetch(u, path.name, span=[0, 262143])
        with path.open("wb") as f:
            f.truncate(size)
            f.write(buf)
    ledger = W / (path.name + ".spans")
    done = read(ledger) if ledger.exists() else []
    with rio.open(path) as src:
        v.update(res=list(src.res), epsg=src.crs.to_epsg())
        assert (
            src.crs.to_epsg() == 26910 and src.res == (1, 1) and src.nodata is not None
        )
        spans = []
        clip = p.envelope.buffer(12)
        if not clip.intersects(sh.box(*src.bounds)):
            return None
        for (y, x), win in src.block_windows(1):
            if not clip.intersects(sh.box(*src.window_bounds(win))):
                continue
            off = int(src.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0)
            size = int(src.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0)
            if (
                off
                and size
                and not any(a <= off and off + size - 1 <= b for a, b in done)
            ):
                spans.append((off, off + size - 1))
    ranges = []
    for a, b in sorted(spans):
        if ranges and a - ranges[-1][1] < 135000 and b - ranges[-1][0] < 8000000:
            ranges[-1][1] = b
        else:
            ranges.append([a, b])
    with path.open("r+b") as f:
        for a, b in ranges:
            _, buf = fetch(u, path.name, span=[a, b])
            f.seek(a)
            f.write(buf)
            f.flush()
            done.append([a, b])
            save(ledger, done)
    return path


host = "https://prd-tnm.s3.amazonaws.com/"
prefix = "StagedProducts/Elevation/1m/Projects/WA_"
utm = Transformer.from_crs(4326, 26910, always_xy=True).transform
inv = Transformer.from_crs(26910, 4326, always_xy=True).transform


def index(p, delim=None):
    import xml.etree.ElementTree as ET

    q = {"list-type": "2", "prefix": p}
    if delim:
        q["delimiter"] = delim
    while True:
        r = ET.fromstring(fetch(host, "S3 " + p, q))
        yield from (
            x.text
            for x in r.findall(
                ".//{*}CommonPrefixes/{*}Prefix" if delim else ".//{*}Key"
            )
        )
        token = r.find("{*}NextContinuationToken")
        if token is None:
            return
        q["continuation-token"] = token.text


def readgrid(g, products):
    p = transform(utm, g)
    x, y, X, Y = p.bounds
    left = 3 * math.floor((x - 12) / 3)
    top = 3 * math.ceil((Y + 12) / 3)
    t = rio.transform.from_origin(left, top, 1, 1)
    z = np.full((int(top - y) + 15, int(X - left) + 15), np.nan, "float32")
    for v in products:
        log = dict(before=df(), url=v["url"])
        path = W / v["url"].split("/")[-1]
        if np.isfinite(z[geometry_mask([p.buffer(5)], z.shape, t, invert=True)]).all():
            v["skipped"] = "complete earlier coverage"
            continue
        try:
            src = tile(v, p)
            log["fetched"] = df()
            if src:
                with rio.open(src) as f:
                    c, r = (~f.transform) * (left, top)
                    assert max(abs(c - round(c)), abs(r - round(r))) < 0.001
                    win = rio.windows.Window(round(c), round(r), z.shape[1], z.shape[0])
                    if not np.isfinite(z).any():
                        t = f.window_transform(win)
                    a = f.read(1, window=win, boundless=True, masked=True).filled(
                        np.nan
                    )
                    mask = geometry_mask([p], z.shape, t, invert=True)
                    v.update(valid=int(np.isfinite(a[mask]).sum()), res=list(f.res))
                    np.copyto(z, a, where=~np.isfinite(z))
            log["used"] = df()
        except (AssertionError, requests.RequestException, RuntimeError, OSError) as ex:
            v["error"] = log["error"] = type(ex).__name__
        finally:
            path.unlink(missing_ok=True)
            (W / (path.name + ".spans")).unlink(missing_ok=True)
            log["deleted"] = df()
            disk = load("disk")
            disk["tiles"].append(log)
            out("disk", disk)
    return z, t, p, geometry_mask([p], z.shape, t, invert=True)


def pierce():
    g = sh.geometry.shape(card["geometry"])
    projects = list(index(prefix, "/"))
    out("projects", projects)
    print(projects)
    urls = set(
        read(ROOT / "data/snowrecon_us_wa_north_follow.json")["source"]["products"]
    )
    for project in projects:
        for cell in ("x59y522", "x59y523"):
            urls.update(
                host + k
                for k in index(project + "TIFF/USGS_1M_10_" + cell + "_")
                if k.endswith(".tif")
            )
    products = [dict(url=u) for u in sorted(urls)]
    out("catalog", products)
    print(products)
    z, t, p, m = readgrid(g, products)
    out(
        "coverage",
        dict(
            required=int(m.sum()),
            valid=int(np.isfinite(z[m]).sum()),
            products=products,
            fit=station(transform(fs.xy, g)),
        ),
    )


from snowrecon_screen118 import permitted_footprint, e, proxy, ski, gate
from snowrecon_eor120 import identity


def geometry():
    from snowrecon_west104 import WA

    blocks = [r for r in read(OLD / "west-blocks.json") if r["state"] == "WA"]
    out("inventory", blocks)
    eligible = [r for r in blocks if r["reason"] == "eligible"]
    for name in ["Skagit", "Snohomish", "Klickitat", "Pierce"]:
        path = W / name
        if path.exists():
            continue
        url, pid, key, total, imp = WA[name]
        meta = fetch(url, "schema " + name, dict(f="json"))
        fields = {x["name"].upper(): x["name"] for x in meta["fields"]}
        oid = meta["objectIdField"]
        code = next(x["corner"][:5] for x in blocks if x["county"] == name)
        ids = sorted(
            {
                j.split("-")[1]
                for x in eligible
                if x["county"] == name
                for j in x["members"]
            }
        )
        pool = {}
        records = {}
        for i in range(0, max(1, len(ids)), 100):
            q = dict(
                f="geojson",
                outFields=",".join(
                    fields[k.upper()]
                    for k in [oid, key, total, imp]
                    if k.upper() in fields
                ),
                outSR=4326,
                geometryPrecision=9,
                returnM="false",
                returnZ="false",
            )
            if name == "Pierce":
                q.update(
                    geometry=",".join(
                        map(
                            str,
                            sh.geometry.shape(card["geometry"]).buffer(0.0002).bounds,
                        )
                    ),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    where="1=1",
                )
            else:
                q.update(objectIds=",".join(ids[i : i + 100]))
            d = fetch(url + "/query", name + " polygons " + str(i), q)
            assert not d.get("exceededTransferLimit")
            for v in d["features"]:
                a = {k.upper(): x for k, x in v["properties"].items()}
                token, flags = (
                    identity(a.get(key.upper()), None, None)
                    if a.get(key.upper())
                    else (None, {})
                )
                for k, col, lim in [("built", imp, 0), ("high_value", total, 999999)]:
                    val = a.get(col.upper())
                    flags[k] = float(val) > lim if val is not None else None
                j = code + "-" + str(a.get(oid.upper(), v.get("id")))
                records[j] = dict(
                    group=pool.setdefault(token, len(pool) + 1) if token else None,
                    flags=flags,
                    g=sh.make_valid(sh.geometry.shape(v["geometry"])).wkb_hex,
                )
        print(name, len(records), len(ids), len(pool))
        save(path, records)


def masks():
    reader = fs.pyogrio.raw.read

    def wa(path, **kw):
        return reader(path.replace("PADUS4_0_State_WA_GDB.zip", "WA.zip"), **kw)

    with patch.dict(fs.SRC, {"wa": ("wa-west", "", "", "")}), patch.object(
        fs.pyogrio.raw, "read", wa
    ):
        pad, own, mgr = fs.pad("wa")
    trust = np.isin(mgr, ["SLB", "SDOL"])
    trees = {
        k: sh.STRtree(sh.get_parts(sh.make_valid(gs)))
        for k, gs in [("fee", pad[(own != "PVT") & ~trust]), ("trust", pad[trust])]
    }
    with fs.fiona.open("zip://" + str(fs.mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        trees["tribal"] = sh.STRtree(
            [
                transform(fs.xy, sh.geometry.shape(v.geometry))
                for v in src.filter(bbox=(-125, 45, -116, 50))
            ]
        )
    sma = [
        sh.from_wkb(p.read_bytes())
        for p in sorted((ROOT / "/tmp/sr74a/land").glob("sma*"))
    ]
    assert len(sma) == 4
    trees["sma"] = sh.STRtree(
        [transform(fs.xy, g) for g in sh.get_parts(sh.make_valid(sma))]
    )
    return trees


def prep():
    with patch.object(ski, "W", W), patch.object(e, "W", W):
        if not (W / "shapes").exists():
            ski.footprints()
        idx = e.operating_index()
    trees = masks()
    records = {}
    ps = {}
    details = {}
    for name in ["Pierce", "Skagit", "Snohomish", "Klickitat"]:
        data = read(W / name)
        records.update(data)
        for k, r in data.items():
            g = fs.polygon(transform(fs.xy, sh.from_wkb(r["g"])))
            p, cuts = permitted_footprint(
                g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
            )
            ps[k] = p
            details[k] = dict(
                area_m2=g.area,
                retained_m2=p.area,
                layers=cuts,
                flags=r["flags"],
                **e.screen(g, idx),
            )
        print(name, len(ps))
        save(W / "land", {k: p.wkb_hex for k, p in ps.items()})
        out("cuts", details)


def mosaics():
    paths = []
    boxes = []
    for n in range(46, 50):
        for w in range(120, 124):
            tileid = f"n{n}w{w}"
            p = fs.mt.CACHE / "dem" / ("USGS_13_" + tileid + ".tif")
            if not p.exists():
                p = W / (tileid + ".tif")
            if not p.exists():
                continue
            with rio.open(p) as src:
                if abs(src.res[0] - 1 / 10800) > 1e-8:
                    continue
                boxes.append(sh.box(*src.bounds))
                paths.append(p)
    return paths, sh.STRtree(boxes)


def land():
    return {k: sh.from_wkb(w) for k, w in read(W / "land").items()}


def union(ps, lots):
    return sh.union_all([ps[k] for k in lots])


def screen():
    ps = land()
    cuts = load("cuts")
    rows = []
    blocks = []
    peaks = read(OLD / "WA-corners.json")
    cache = mosaics()
    for name in ["Snohomish", "Klickitat", "Skagit"]:
        data = read(W / name)
        for r in load("inventory"):
            if r["county"] != name or r["reason"] != "eligible":
                continue
            k = r["corner"]
            members = r["members"]
            root = peaks[k]
            point = sh.Point(fs.xy(root["lon"], root["lat"]))
            block = dict(
                corner=k,
                members=members,
                county=name,
                gap_m=point.distance(ps[k]) if ps[k].area else None,
                layouts=[],
                edges={},
            )
            blocks.append(block)
            if not data[k]["group"] or not ps[k].area or block["gap_m"] > 12:
                block["status"] = (
                    "ownership_unverified"
                    if not data[k]["group"]
                    else "missing retained corner"
                )
                continue
            adj = defaultdict(set)
            for i in members:
                for j in members:
                    if i >= j:
                        continue
                    edge = (
                        ps[i].boundary.intersection(ps[j].boundary).length
                        if ps[i].area and ps[j].area
                        else 0
                    )
                    same = data[k]["group"] == data[i]["group"] == data[j]["group"]
                    block["edges"][i + "+" + j] = dict(edge_m=edge, same=same)
                    if same and edge > 0:
                        adj[i].add(j)
                        adj[j].add(i)
            queue = {(k,)}
            while queue:
                lots = queue.pop()
                key = "+".join(lots)
                if key in block["layouts"]:
                    continue
                block["layouts"].append(key)
                if len(lots) < 3:
                    queue.update(
                        tuple(sorted(lots + (j,)))
                        for j in set.union(*(adj[j] for j in lots)) - set(lots)
                    )
                p = union(ps, lots)
                parts = [
                    q
                    for q in sh.get_parts(p)
                    if q.area and all(q.intersection(ps[j]).area > 0 for j in lots)
                ]
                v = dict(
                    id=key,
                    corner=k,
                    lots=lots,
                    area_m2=p.area,
                    parts_m2=[q.area for q in sh.get_parts(p)],
                )
                rows.append(v)
                if not parts:
                    v["status"] = "disconnected"
                    continue
                p = min(parts, key=point.distance)
                v["fit"] = f = station(p)
                v["status"] = f["status"]
                if any(cuts[j]["inside_or_5m"] for j in lots):
                    v["status"] = "not a lead: resort or club land"
                    continue
                if f["status"] != "qualified":
                    continue
                try:
                    with patch.object(e, "mosaics", return_value=cache):
                        a = v["estimate"] = proxy(p)
                except rio.errors.RasterioError:
                    v["status"] = "missing_cache"
                    continue
                if a["status"] != "estimate":
                    v["status"] = a["status"]
                    continue
                a["margin_m"] = a["max_m"] - f["floor_m"]
                v["status"] = (
                    "shortlist"
                    if a["r_p90"] >= 150 and a["margin_m"] >= 0
                    else "coarse only"
                )
                if v["status"] == "shortlist":
                    print(key, a)
            block["status"] = "screened"
        out("blocks", blocks)
        out("layouts", rows)
        print(name, len(blocks), Counter(v["status"] for v in rows))


def fill():
    key = "n49w122"
    url = (
        host
        + "StagedProducts/Elevation/13/TIFF/current/"
        + key
        + "/USGS_13_"
        + key
        + ".tif"
    )
    dst = W / (key + ".tif")
    ps = land()
    regions = [
        transform(fs.ll, union(ps, r["members"])).envelope.buffer(0.015)
        for r in load("inventory")
        if r["reason"] == "eligible" and r["county"] in ("Skagit", "Snohomish")
    ]
    if not dst.exists():
        size, buf = fetch(url, key, span=[0, 262143])
        with dst.open("wb") as h:
            h.truncate(size)
            h.write(buf)
    known = [
        x["span"]
        for x in load("disk")["requests"]
        if x["kind"] == key and x["status"] == 206
    ]
    spans = []
    with rio.open(dst) as f:
        for (y, x), win in f.block_windows(1):
            if not any(g.intersects(sh.box(*f.window_bounds(win))) for g in regions):
                continue
            a = int(f.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1))
            n = int(f.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1))
            if not any(lo <= a and a + n - 1 <= hi for lo, hi in known):
                spans.append((a, a + n - 1))
    ranges = []
    for a, b in sorted(spans):
        if ranges and a - ranges[-1][1] < 1300000 and b - ranges[-1][0] < 12000000:
            ranges[-1][1] = b
        else:
            ranges.append([a, b])
    print("ranges", len(ranges), sum(b - a + 1 for a, b in ranges))
    with dst.open("r+b") as h:
        for a, b in ranges:
            _, buf = fetch(url, key, span=[a, b])
            h.seek(a)
            h.write(buf)


def pierce_review():
    data = read(W / "Pierce")
    raw = {k: transform(fs.xy, sh.from_wkb(v["g"])) for k, v in data.items()}
    parts = []
    matched = []
    for x in card["parcel_shapes"]:
        p = transform(fs.xy, sh.geometry.shape(x))
        a, k = max((p.intersection(g).area / p.area, j) for j, g in raw.items())
        assert a > 0.99
        matched.append(k)
        parts.append(
            dict(
                feature=k,
                coverage=a,
                neighbors={
                    j: g.boundary.intersection(raw[k].boundary).length
                    for j, g in raw.items()
                    if j != k and raw[k].intersects(g)
                },
            )
        )
    ps = land()
    with patch.object(e, "W", W):
        tree, features = e.operating_index()
    g = transform(fs.xy, sh.geometry.shape(card["geometry"]))
    op = g.distance(tree.geometries[tree.nearest(g)])
    prev = read(ROOT / "data/snowrecon_us_finish_pierce_ut.json")
    dnr = next(x for x in prev["attempts"] if x.get("http") == 403)
    site = load("coverage")
    assert site["valid"] < site["required"]
    from itertools import combinations

    reduced = []
    for n in [1, 2, 3]:
        for lots in combinations(matched, n):
            p = union(ps, lots)
            reduced.append(
                dict(
                    lots=lots,
                    fit=station(p),
                    parts_m2=[q.area for q in sh.get_parts(p)],
                )
            )
    out(
        "pierce",
        dict(
            id=UID,
            day=load("disk")["start"]["utc"][:10],
            result="pending_lidar",
            source=site,
            dnr=dict(
                url=dnr["url"],
                prior=403,
                retried=False,
                independent_controls=0,
                used=False,
            ),
            lots=parts,
            ownership="ownership_unverified",
            variants=reduced,
            county_fit=station(union(ps, matched)),
            nearest_operating_m=op,
            resort_control="unresolved",
            deed="unknown",
            exchange="unknown",
            record_class="unknown",
            winter="unknown",
            easement="unknown",
            sale="unknown",
            steep="unknown",
            exposure="unknown",
            capacity="unknown",
        ),
    )


def peak():
    import csv, io, zipfile
    from pyproj import Geod

    url = (
        host + "StagedProducts/GeographicNames/DomesticNames/DomesticNames_WA_Text.zip"
    )
    blob = fetch(url, "S3 GNIS WA")
    geo = Geod(ellps="WGS84")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        rows = csv.DictReader(
            io.TextIOWrapper(z.open("Text/DomesticNames_WA.txt"), "utf-8-sig"),
            delimiter="|",
        )
        opts = []
        for r in rows:
            if (
                r["feature_class"] != "Summit"
                or not r["prim_long_dec"]
                or not r["prim_lat_dec"]
            ):
                continue
            x, y = float(r["prim_long_dec"]), float(r["prim_lat_dec"])
            d = geo.inv(*card["cat_line"][-1], x, y)[2]
            opts.append((d, r["feature_name"], r["feature_id"], x, y))
    d, name, i, x, y = min(opts)
    print(sorted(opts)[:3])
    with rio.open(fs.mt.CACHE / "dem/USGS_13_n48w122.tif") as ds:
        h = float(next(ds.sample([(x, y)]))[0])
    out(
        "peak",
        dict(
            gnis=i,
            source=url,
            summit=name,
            point=[x, y],
            route_high=card["cat_line"][-1],
            distance_m=d,
            elevation_10m=h,
            photo="unknown",
        ),
    )


def product_index():
    import re

    items = {}
    for project in load("projects"):
        keys = list(index(project + "TIFF/"))
        for k in keys:
            m = re.search(r"_x(\d+)y(\d+)_", k)
            if not m or not k.endswith(".tif"):
                continue
            x, y = map(int, m.groups())
            items[host + k] = [
                x * 10000 - 6,
                (y - 1) * 10000 - 6,
                (x + 1) * 10000 + 6,
                y * 10000 + 6,
            ]
        save(W / "products", items)
    print(len(items))


from snowrecon_stops110 import route_grid
import snowrecon_eor_native120 as native


def chosen(ps, r):
    p = union(ps, r["lots"])
    peak = read(OLD / "WA-corners.json")[r["corner"]]
    pt = sh.Point(fs.xy(peak["lon"], peak["lat"]))
    return min(
        (
            q
            for q in sh.get_parts(p)
            if q.area and all(q.intersection(ps[j]).area for j in r["lots"])
        ),
        key=pt.distance,
    )


def products(g):
    p = transform(utm, g).buffer(12)
    return [
        dict(url=k) for k, b in read(W / "products").items() if sh.box(*b).intersects(p)
    ]


def rank():
    ps = land()
    prior = read(OLD / "west-layouts.json")
    rows = load("layouts")
    ranked = sorted(
        (
            x
            for x in rows
            if x["status"]
            in ("shortlist", "below twelve", "native queue", "cited native")
        ),
        key=lambda r: (
            r["estimate"]["margin_m"] < 145,
            -r["estimate"]["r_median"],
            len(r["lots"]),
            r["id"],
        ),
    )
    seen = set()
    selected = []
    rest = []
    for r in ranked:
        k = r["id"]
        r["prior"] = prior.get(k, {}).get("reason")
        if r["prior"] == "fail":
            r["status"] = "cited native"
            continue
        if r["corner"] in seen:
            rest.append(r)
            continue
        seen.add(r["corner"])
        selected.append(r)
    selected = (selected + rest)[:12]
    for r in ranked:
        if r["status"] != "cited native":
            r["status"] = "native queue" if r in selected else "below twelve"
    out("layouts", rows)
    out("ranking", [r["id"] for r in ranked])
    for r in selected:
        r["products"] = products(transform(fs.ll, chosen(ps, r)))
        print(
            r["id"],
            r["estimate"]["r_median"],
            [v["url"].split("/")[-3] for v in r["products"]],
        )
    out("selected", selected)
    print("Pierce", products(sh.geometry.shape(card["geometry"])))


def measure():
    ps = land()
    results = load("native") if (D / "native.json").exists() else {}
    for r in load("selected"):
        k = r["id"]
        if k in results:
            continue
        g = transform(fs.ll, chosen(ps, r))
        grid = readgrid(g, r["products"])
        with patch.multiple(
            native,
            grid=lambda _: grid,
            inv=inv,
            route_grid=lambda z, t, _: route_grid(z, t, 26910),
        ):
            r["result"] = native.measure(r)
        if (
            "stops" in r
            and r["stops"]["longest"]
            and r["stops"]["longest"]["drop_m"] >= 145
        ):
            assert df()["free"] >= 6 * 2**30
            np.save(W / (k + ".npy"), grid[0])
            save(W / (k + ".affine"), list(grid[1]))
        if "stops" in r:
            stop = r["stops"]["best"] or r["stops"]["longest"]
            if stop:
                r["miss_m"] = 150 - stop["drop_m"]
        print(k, r["result"], r.get("miss_m"), r["valid"], r["cells"])
        results[k] = r
        out("native", results)


def refresh():
    ps = land()
    cache = mosaics()
    rows = load("layouts")
    for r in rows:
        if r["status"] != "missing_cache":
            continue
        p = chosen(ps, r)
        with patch.object(e, "mosaics", return_value=cache):
            a = r["estimate"] = proxy(p)
        if a["status"] == "estimate":
            a["margin_m"] = a["max_m"] - r["fit"]["floor_m"]
            r["status"] = (
                "shortlist"
                if a["r_p90"] >= 150 and a["margin_m"] >= 0
                else "coarse only"
            )
        else:
            r["status"] = "no 10 m cell center"
        print(r["id"], r["status"])
    out("layouts", rows)


def locations():
    from snowrecon_id83 import travel
    import snowrecon_dossiers as dossiers

    ps = land()
    pins = {
        UID: dict(
            id="Pierce · " + UID,
            outlines={str(i): g for i, g in enumerate(card["parcel_shapes"])},
        )
    }
    geo = {UID: sh.geometry.shape(card["geometry"])}
    for r in load("layouts"):
        k = r["id"]
        lots = r["lots"]
        pins[k] = dict(
            id="WA · " + " + ".join(lots),
            outlines={
                j: sh.geometry.mapping(transform(fs.ll, ps[j].simplify(1)))
                for j in lots
            },
        )
        geo[k] = transform(fs.ll, union(ps, lots))
    out("locations", pins)
    out("travel", travel(geo))
    dossiers.build_us()


def guard():
    paths = gate.paths
    ps = land()
    layers = mosaics()
    outrows = {}
    for r in load("layouts"):
        if "prior" not in r:
            continue
        g = chosen(ps, r)
        track = []

        def trace(z, t, **kwargs):
            for v in paths(z, t, **kwargs):
                track.append(
                    sh.LineString(
                        [
                            t * (i % z.shape[1] + 0.5, i // z.shape[1] + 0.5)
                            for i in v["cells"]
                        ]
                    )
                )
                yield v

        with patch.object(gate, "paths", trace), patch.object(
            e, "mosaics", return_value=layers
        ):
            check = proxy(g)
        assert check["return_m"] == r["estimate"]["return_m"]
        m = {j: ps[j].intersection(track[0]).length for j in r["lots"]}
        route = [j for j, x in m.items() if x > 0]
        f = station(g.intersection(union(ps, route)))
        outrows[r["id"]] = dict(
            track_m=m,
            route_fit=f,
            centroid_only=[j for j, x in m.items() if not x],
            status=r["status"],
        )
        if r["status"] == "native queue":
            print(r["id"], r["fit"]["floor_m"], f["floor_m"])
    out("guard", outrows)


def independent():
    # Other hosts only. Reserve the native reader's remaining budget before consolidation.
    import sys

    with patch.object(sys.modules[__name__], "D", W):
        out("disk", dict(requests=[]))
        review()
        photos()


def photos():
    p = read(US / "wa124/peak.json")
    q = dict(
        action="query",
        format="json",
        generator="search",
        gsrsearch='"Frog Mountain" "Pierce" Washington',
        gsrnamespace=6,
        gsrlimit=15,
        prop="imageinfo",
        iiprop="url|extmetadata",
    )
    try:
        v = fetch("https://commons.wikimedia.org/w/api.php", "Commons search", q)
        pages = v.get("query", {}).get("pages", {})
        print("Commons", list(x["title"] for x in pages.values()))
        p["commons"] = len(pages) if "error" not in v else "unknown"
    except (ValueError, requests.RequestException):
        p["commons"] = "unknown"
    save(US / "wa124/peak.json", p)


def review():
    from snowrecon_west104 import WA
    from snowrecon_dd_west import classify

    ps = land()
    results = {}
    for r in read(US / "wa124/selected.json"):
        k = r["id"]
        lots = r["lots"]
        county = "Skagit" if k.startswith("53057") else "Snohomish"
        url, pid, key, total, imp = WA[county]
        meta = fetch(url, "adjoining fields", dict(f="json"))
        oid = meta["objectIdField"]
        fields = {x["name"].upper(): x["name"] for x in meta["fields"]}
        mail = [v for j, v in fields.items() if "MAIL" in j or "ADDR" in j]
        print(county, mail)
        g = transform(fs.ll, union(ps, lots))
        q = dict(
            f="geojson",
            outFields=",".join([oid, fields[key.upper()]] + mail),
            outSR=4326,
            geometryPrecision=9,
            returnM="false",
            returnZ="false",
            geometry=",".join(map(str, g.buffer(0.0001).bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            where="1=1",
        )
        features = []
        offset = 0
        while True:
            data = fetch(
                url + "/query",
                "neighbors " + k,
                dict(q, resultOffset=offset, orderByFields=oid, resultRecordCount=500),
            )
            features += data["features"]
            if not data.get("exceededTransferLimit"):
                break
            offset += 500
        raw = {}
        labels = {}
        types = {}
        triggers = {}
        letters = {}
        for v in features:
            a = v["properties"]
            j = k[:6] + str(a.get(oid, v.get("id")))
            if not v["geometry"]:
                continue
            raw[j] = fs.polygon(
                transform(fs.xy, sh.make_valid(sh.geometry.shape(v["geometry"])))
            )
            name = a.get(fields[key.upper()]) or ""
            labels[j], flags = identity(name, None, None)
            types[j] = classify(name)
            letters[j] = tuple(str(a.get(t) or "").strip().lower() for t in mail)
            triggers[j] = bool(
                flags.get("club_trigger")
                or identity(" ".join(letters[j]), None, None)[1].get("club_trigger")
            )
        assert all(j in raw for j in lots)
        x = labels[lots[0]]
        ns = {}
        for j, p in raw.items():
            if j in lots:
                continue
            hits = {
                i: p.boundary.intersection(raw[i].boundary).length
                for i in lots
                if p.intersects(raw[i])
            }
            if hits:
                ns[j] = dict(
                    shared_m=hits, same=bool(x and labels[j] == x), signal=triggers[j]
                )
        results[k] = dict(
            contacts=ns,
            fields=len(mail),
            mail_equal=all(any(letters[i]) for i in lots)
            and len({letters[i] for i in lots}) == 1,
            verified=bool(x and all(labels[i] == x for i in lots)),
            record_class=types[lots[0]],
            trigger=any(triggers[i] for i in lots),
            indirect="unknown",
        )
        save(US / "wa124/neighbors.json", results)


def highpoint():
    import sys
    from pyproj import Geod
    from snowrecon_screen118 import gate

    with patch.object(sys.modules[__name__], "D", W):
        p = read(US / "wa124/peak.json")
        g = sh.geometry.shape(card["geometry"])
        from rasterio.mask import mask

        with rio.open(fs.mt.CACHE / "dem/USGS_13_n48w122.tif") as ds:
            z, t = mask(ds, [g], crop=True, filled=False)
            y, x = np.unravel_index(z[0].argmax(), z[0].shape)
            point = t * (x + 0.5, y + 0.5)
            p.update(
                high=point,
                high_m=float(z[0, y, x]),
                from_high_m=Geod(ellps="WGS84").inv(*point, *p["point"])[2],
            )
        try:
            d = fetch(
                "https://commons.wikimedia.org/w/api.php",
                "Commons summit metadata",
                dict(
                    action="query",
                    format="json",
                    list="search",
                    srsearch='"Frog Mountain"',
                    srnamespace=6,
                    srlimit=24,
                ),
            )
            print(
                d.get("error", {}).get("code"),
                [x["title"] for x in d.get("query", {}).get("search", [])],
            )
            p["broader_query"] = d.get("error", {}).get("code") or len(
                d["query"]["search"]
            )
        except (ValueError, requests.RequestException):
            p["broader_query"] = "unknown"
        save(US / "wa124/peak.json", p)


def may_review(f, verified, stop):
    return bool(
        verified
        and f["status"] == "qualified"
        and f["n"] >= 6
        and stop
        and stop["start_m"] >= f["floor_m"]
        and stop["road_m"] <= 1000
        and stop["drop_m"] >= 145
    )


def routes():
    from snowrecon_eor_routes120 import q, terrain, loop
    from rasterio import Affine

    ps = land()
    ns = load("neighbors")
    results = {}
    for k, r in load("native").items():
        if not (W / (k + ".npy")).exists():
            continue
        z = np.load(W / (k + ".npy"), mmap_mode="r")
        t = Affine(*read(W / (k + ".affine"))[:6])
        g = chosen(ps, r)
        geo = transform(fs.ll, g)
        p = transform(utm, geo)
        a, b = route_grid(z, t, 26910)
        job = native.n.row(k, geo)
        win = z, t, job, p, inv
        pick = dict(r["stops"]["best"] or r["stops"]["inside"] or r["stops"]["longest"])
        for name, key in [("head", "start_cell"), ("bottom", "stop_cell")]:
            pick[name] = inv(*q.mt.rt.coords(b, pick[key], a.shape))
        sw = dict(best=pick, fit=r["fit"])
        with patch.object(loop, "smaller", return_value=(a, b)):
            route = q.paths(win, sw)
            paths = [
                transform(fs.xy, sh.LineString(x["polyline"]))
                for x in route["paths"].values()
                if x
            ]
            tracks = {
                j: sum(l.intersection(ps[j]).length for l in paths) for j in r["lots"]
            }
            used = [j for j, x in tracks.items() if x > 0]
            f = station(g.intersection(union(ps, used)))
            v = dict(pick=pick, route=route, track_m=tracks, route_fit=f)
            if f["status"] == "qualified":
                sw["fit"] = f
                pick["margin_m"] = pick["start_m"] - f["floor_m"]
                m = terrain(win, sw)
                m["above_floor_m"] = pick["margin_m"]
                v.update(
                    terrain=m,
                    reason=q.reason(m, sw, route),
                    review=may_review(f, ns[k]["verified"], pick),
                )
            else:
                v.update(reason=f["status"], review=False)
            results[k] = v
            print(k, v["reason"])
    out("routes", results)


def finish():
    d = load("disk")
    d["requests"].extend(read(W / "disk.json")["requests"])
    d["requests"].sort(key=lambda r: r["utc"])
    d["total_bytes"] = sum(x["bytes"] for x in d["requests"])
    assert d["total_bytes"] <= 2**30
    d.update(freed_bytes=remove(W), after_cleanup=df())
    out("disk", d)


def overlays():
    from snowrecon_eor_dd120 import NCED, permit
    import sys

    allps = land()
    areas = {UID: transform(fs.xy, sh.geometry.shape(card["geometry"]))}
    areas.update({r["id"]: chosen(allps, r) for r in load("selected")})
    archive = fs.mt.CACHE / "wa-west/WA.zip"
    info, _, geoms, _ = fs.pyogrio.raw.read(
        f"/vsizip/{archive}/PADUS4_0_StateWA.gdb",
        layer="PADUS4_0Easement_State_WA",
        columns=[],
    )
    from pyproj import CRS

    assert CRS(info["crs"]).to_epsg() == 5070
    easements = sh.STRtree(sh.make_valid(sh.from_wkb(geoms)))
    with patch.object(e, "W", W):
        idx, raw = e.operating_index()
    report = {
        k: dict(
            operating_m=p.distance(idx.geometries[idx.nearest(p)]),
            pad_m2=p.intersection(fs.clip(easements, p.envelope.buffer(5))).area,
        )
        for k, p in areas.items()
    }
    with patch.object(sys.modules[__name__], "D", W):
        for kind, url in [("ski_permit", permit + "/1"), ("NCED", NCED)]:
            for k, p in areas.items():
                try:
                    bbox = transform(
                        fs.ll, p.buffer(25000 if kind == "ski_permit" else 50)
                    ).bounds
                    v = fetch(
                        url + "/query",
                        kind + " " + k,
                        dict(
                            f="geojson",
                            where="1=1",
                            geometryType="esriGeometryEnvelope",
                            geometry=",".join(map(str, bbox)),
                            inSR=4326,
                            outSR=5070,
                            spatialRel="esriSpatialRelIntersects",
                            returnGeometry="true",
                        ),
                    )
                    assert not v.get("exceededTransferLimit")
                    gs = [
                        sh.make_valid(sh.geometry.shape(x["geometry"]))
                        for x in v["features"]
                        if x["geometry"]
                    ]
                    report[k][kind] = dict(
                        url=url,
                        hits=len(gs),
                        area_m2=p.intersection(sh.union_all(gs)).area,
                        nearest_m=min((q.distance(p) for q in gs), default=None),
                    )
                except (
                    ValueError,
                    KeyError,
                    AssertionError,
                    RuntimeError,
                    requests.RequestException,
                ) as ex:
                    report[k][kind] = dict(url=url, unknown=type(ex).__name__)
    out("overlays", report)


def reconcile():
    blocks = load("inventory")
    out(
        "excluded",
        dict(
            blues=[
                k
                for k, r in read(US / "rescreen106/blocks.json").items()
                if r["status"] == "ownership_unverified"
            ],
            cascades={
                r["corner"]: r["reason"] for r in blocks if r["reason"] != "eligible"
            },
        ),
    )
    prior = read(OLD / "west-layouts.json")
    out(
        "cited",
        {
            r["id"]: prior[r["id"]]
            for r in load("layouts")
            if r["status"] == "cited native"
        },
    )
    out(
        "prior",
        dict(
            verified=read(US / "eor123/review.json")["verified_leads"],
            measured=read(US / "eor123/measured.json"),
            shortlist=read(US / "eor123/shortlist.json"),
        ),
    )
    g = land()["53061-319021"]
    with patch.object(e, "W", W):
        tree, features = e.operating_index()
    hits = tree.query(g, predicate="intersects")
    assert len(hits) == 1 and features[hits[0]]["kind"] == "runs"
    out(
        "signal",
        dict(
            feature="53061-319021",
            length_m=g.intersection(tree.geometries[hits[0]]).length,
            source="https://www.openstreetmap.org/way/6141429",
            use="backcountry Nordic",
            linked_areas=0,
            control="unknown",
        ),
    )


def summary():
    results = load("native")
    assert len(results) == 12
    out(
        "summary",
        dict(
            leads=0,
            counts=Counter(x["result"] for x in results.values()),
            layouts=Counter(x["status"] for x in load("layouts")),
            archive=[
                dict(reason=k, count=n)
                for k, n in Counter(x["reason"] for x in load("inventory")).items()
            ],
            pending=[UID] + [k for k, v in results.items() if "stops" not in v],
            controls="Sweet Grass and Adams unresolved",
        ),
    )


def tiny():
    rows = load("layouts")
    ps = land()
    for r in rows:
        if r["status"] != "no 10 m cell center":
            continue
        p = chosen(ps, r)
        x, y, X, Y = p.bounds
        left, bottom = np.floor([x / 10, y / 10]) * 10 - 20
        right, top = np.ceil([X / 10, Y / 10]) * 10 + 20
        t = rio.transform.from_origin(left, top, 10, 10)
        cells = geometry_mask(
            [p], (int((top - bottom) / 10), int((right - left) / 10)), t, invert=True
        )
        assert not cells.any()
        r["coarse_cells"] = 0
        r.pop("estimate", None)
    out("layouts", rows)


def geosearch():
    import sys

    p = load("peak")
    with patch.object(sys.modules[__name__], "D", W):
        try:
            d = fetch(
                "https://commons.wikimedia.org/w/api.php",
                "Commons near GNIS",
                dict(
                    action="query",
                    format="json",
                    list="geosearch",
                    gscoord="%s|%s" % (p["point"][1], p["point"][0]),
                    gsradius=2000,
                    gsnamespace=6,
                    gslimit=50,
                ),
            )
            photos = d.get("query", {}).get("geosearch", [])
            p["nearby_files"] = len(photos) if "query" in d else "unknown"
            print([x["title"] for x in photos][:8])
        except (requests.RequestException, ValueError):
            p["nearby_files"] = "unknown"
    out("peak", p)


def run():
    """Rebuild from a clean output directory, before rebuilding the shared viewer targets."""
    if D.exists() and (D / "native.json").exists():
        raise FileExistsError("use a clean output directory")
    start()
    pierce()
    geometry()
    prep()
    pierce_review()
    peak()
    product_index()
    assert {x["url"] for x in products(sh.geometry.shape(card["geometry"]))} == {
        x["url"] for x in load("catalog")
    }
    fill()
    screen()
    refresh()
    tiny()
    rank()
    guard()
    independent()
    highpoint()
    geosearch()
    overlays()
    reconcile()
    measure()
    routes()
    summary()
    locations()
    finish()
