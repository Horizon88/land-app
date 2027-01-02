"""Verify #792 samples before extracting the Baker high point or D8 cells."""

import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import numpy as np
import requests
import snowrecon_eor123 as e
from snowrecon_eor123 import b, fs, read, save, sh, transform

from data.snowrecon_us_baker125 import build as old

W = old.W
D = Path(__file__).resolve().parent


def put(k, v):
    (D / (k + ".json")).write_text(
        json.dumps(v, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    )


session = requests.Session()
session.trust_env = False
session.headers.update(
    {
        "User-Agent": "SnowRecon/21.26 Baker public terrain and summit research (github.com/Horizon88/land-app)",
        "Accept-Encoding": "identity",
    }
)


def request(tag, url, params=None, span=None, limit=16000000):
    log = read(D / "requests.json") if (D / "requests.json").exists() else []
    host = urlsplit(url).hostname
    previous = [v for v in log if v["host"] == host]
    if any(v["status"] in (401, 403, 499, 429, 503) for v in previous):
        return
    if previous and not span:
        time.sleep(
            max(
                0,
                5.1
                - (
                    time.time()
                    - datetime.fromisoformat(previous[-1]["utc"]).timestamp()
                ),
            )
        )
    free = shutil.disk_usage(".").free
    assert free > 6 * 2**30 and sum(r["bytes"] for r in log) + limit < 2**30
    item = {
        "tag": tag,
        "url": url,
        "host": host,
        "span": span,
        "utc": datetime.now(timezone.utc).isoformat(),
        "free": free,
        "status": "error",
        "retry_after": None,
        "bytes": 0,
    }
    log.append(item)
    try:
        with session.get(
            url,
            params=params,
            headers={"Range": f"bytes={span[0]}-{span[1]}"} if span else {},
            stream=True,
            timeout=(8, 50),
            allow_redirects=False,
        ) as resp:
            item.update(
                status=resp.status_code, retry_after=resp.headers.get("Retry-After")
            )
            if resp.is_redirect:
                item["redirect"] = resp.headers["Location"].split("?")[0]
            if resp.status_code != (206 if span else 200):
                return
            data = resp.raw.read(limit + 1, decode_content=True)
            item["bytes"] = len(data)
            if span:
                cr = resp.headers["Content-Range"]
                assert (
                    cr.startswith(f"bytes {span[0]}-{span[1]}/") and len(data) == limit
                )
                return int(cr.split("/")[-1]), data
            if len(data) <= limit:
                return data
    except (requests.RequestException, OSError) as exc:
        item["failure"] = type(exc).__name__
    finally:
        put("requests", log)
        if not span:
            print(tag, item["status"], item["bytes"])


def fetch(url, a, z):
    return request("USGS window", url, span=[a, z], limit=z - a + 1)


def outlines():
    geo = W / "geometry41001"
    if not geo.exists():
        with patch.object(
            e, "get", lambda u, tag, params: json.loads(request(tag, u, params))
        ):
            data = e.query(
                e.CODE,
                "FID,MapTaxlot",
                sh.union_all(
                    [transform(fs.xy, transform(old.ll, p)) for p in old.parts.values()]
                ).bounds,
            )
        rows = [
            sh.make_valid(sh.geometry.shape(f["geometry"]))
            for f in data
            if f.get("geometry")
        ]
        raw = {}
        for k, g in old.parts.items():
            p = transform(fs.xy, transform(old.ll, g))
            (lot,) = [a for a in rows if a.intersection(p).area > 0.99 * p.area]
            raw[k] = lot.wkb_hex
        save(geo, raw)
    if not (W / "land41001").exists():
        trees = e.masks()
        ps = {}
        for k, w in read(geo).items():
            g = sh.from_wkb(w)
            p, _cuts = e.permitted_footprint(
                g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
            )
            assert abs(p.area - old.load("neighbors")[k]["area_m2"]) < 0.01
            ps[k] = p.wkb_hex
        save(W / "land41001", ps)
    save(W / "groups41001.json", [list(old.parts)])


def native():
    outlines()
    log = {"start": e.df(), "requests": [], "tiles": []}
    save(W / "disk.json", log)
    with patch.multiple(b, W=W, D=W), patch.object(b.native, "fetch", fetch):
        try:
            b.stage()
        finally:
            for f in W.glob("USGS_1M_11_x40y497*"):
                f.unlink()
        checks = {}
        for k in old.keys:
            z, _t, _p, mask = b.crop(b.union(b.shapes(), k.split("-")))
            summary = old.load(k)
            sha = hashlib.sha256(z[mask].tobytes()).hexdigest()
            checks[k] = {
                "sha256": sha,
                "expected": summary["sha256"],
                "cells": int(mask.sum()),
                "match": sha == summary["sha256"],
            }
            print(k, checks[k])
            put(
                "verification",
                {"tiles": read(W / "disk.json")["tiles"], "checks": checks},
            )
            if sha != summary["sha256"]:
                raise ValueError("hash mismatch")


def window():
    verified = read(D / "verification.json")["checks"]
    assert set(verified) == set(old.keys) and all(r["match"] for r in verified.values())
    with patch.object(b, "W", W):
        z, t, p, mask = b.crop(b.union(b.shapes(), old.first.split("-")))
    assert hashlib.sha256(z[mask].tobytes()).hexdigest() == old.x["sha256"]
    return z, t, p, mask


def high():
    z, t, p, mask = window()
    value = float(z[mask].max())
    assert value == old.x["max_m"]
    rows, cols = np.nonzero(mask & (z == value))
    i, j = int(rows[0]), int(cols[0])
    pt = t * (j + 0.5, i + 0.5)
    assert p.contains(sh.Point(pt))
    lonlat = b.inv(*pt)
    rec = {
        "lonlat": lonlat,
        "epsg": 26911,
        "xy": pt,
        "row": i,
        "column": j,
        "transform": list(t)[:6],
        "equal_maxima": len(rows),
        "elevation_m": value,
        "inside": True,
    }
    put("high", rec)
    print(rec)


def sources():
    import snowrecon_exposure as ex
    import snowrecon_queue113 as q

    z, t, _p, mask = window()
    project = q.mt.f.n.w.projector(old.x["endpoint"]["head"][0])[0]
    line = transform(
        project, sh.LineString(old.x["route"]["paths"]["descent"]["polyline"])
    )
    target = b.geometry_mask([line.buffer(50, quad_segs=64)], z.shape, t, invert=True)
    link = ex.flow(z, target)
    angle = ex.slope(z, 1)
    source = mask & ex.band(angle) & target.ravel()[link]
    y, x = np.nonzero(source)
    iy, ix = np.divmod(link[source], z.shape[1])
    pts = sh.points(t.c + ix + 0.5, t.f - iy - 0.5)
    chain = sh.line_locate_point(line, pts)
    touch = sh.line_interpolate_point(line, chain)
    ty = np.floor(t.f - sh.get_y(touch)).astype(int)
    tx = np.floor(sh.get_x(touch) - t.c).astype(int)
    drops = z[source].astype(float) - z[ty, tx]
    gy, gx = np.gradient(z)
    aspect = np.degrees(np.arctan2(-gx[source], gy[source])) % 360
    table = []
    for n in np.flatnonzero(drops > 0):
        table.append(
            [
                int(y[n]),
                int(x[n]),
                int(iy[n]),
                int(ix[n]),
                float(chain[n]),
                float(angle[y[n], x[n]]),
                float(aspect[n]),
                float(z[y[n], x[n]]),
                float(z[iy[n], ix[n]]),
                float(z[ty[n], tx[n]]),
                float(drops[n]),
            ]
        )
    ref = old.x["route"]["exposure"]
    assert (
        len(table) == ref["area_m2"] == 1820
        and max(r[5] for r in table) == ref["steepest_deg"]
        and max(table, key=lambda r: r[7])[10] == ref["drop_m"]
    )
    save(W / "cells", table)
    print("cells", len(table), line.length)


def peaks():
    import csv
    import io
    import zipfile

    import snowrecon_cells120 as cells

    h = read(D / "high.json")
    blob = request(
        "GNIS Oregon",
        "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_OR_Text.zip",
    )
    rows = csv.DictReader(
        io.TextIOWrapper(
            io.BytesIO(
                zipfile.ZipFile(io.BytesIO(blob)).read("Text/DomesticNames_OR.txt")
            ),
            "utf-8-sig",
        ),
        delimiter="|",
    )
    nearby = []
    for r in rows:
        if r["feature_class"] != "Summit" or not r["prim_long_dec"]:
            continue
        point = float(r["prim_long_dec"]), float(r["prim_lat_dec"])
        az, _, d = cells.geo.inv(*h["lonlat"], *point)
        if d <= 10000:
            nearby.append(
                {
                    "gnis": r["feature_id"],
                    "summit": r["feature_name"],
                    "point": point,
                    "bearing_deg": az % 360,
                    "distance_m": d,
                }
            )
    origin = {"point": h["lonlat"], "z": h["elevation_m"]}
    records = sorted(nearby, key=lambda r: r["distance_m"])
    put("candidates", records)
    with patch.object(cells, "W", W):
        for n in records:
            for i, j in cells.tiles(sh.LineString([origin["point"], n["point"]])):
                path = cells.tilepath(i, j)
                if not path.exists():
                    data = request(
                        "profile",
                        f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{i}/{j}.png",
                    )
                    if data:
                        path.write_bytes(data)
            print(n["summit"], cells.profile(origin, n))
        put("profiles", cells.evaluate(0, {"origin": origin, "nearby": records}))
    u = "https://overpass-api.de/api/interpreter"
    data = request(
        "OSM peaks",
        u,
        {
            "data": "[out:json][timeout:20];node[natural=peak](around:10000,"
            + ",".join(map(str, h["lonlat"][::-1]))
            + ");out;"
        },
    )
    if data:
        put(
            "osm",
            [
                {
                    "id": f["id"],
                    "point": [f["lon"], f["lat"]],
                    "name": f["tags"].get("name"),
                    "elevation": f["tags"].get("ele"),
                }
                for f in json.loads(data)["elements"]
            ],
        )


def detail():
    from rasterio.io import MemoryFile
    from rasterio.transform import Affine

    table = read(W / "cells")
    t = Affine(*read(D / "high.json")["transform"])
    coords = [t * (j + 0.5, i + 0.5) for i, j, *_ in table]
    x, y, X, Y = sh.MultiPoint(coords).buffer(60).bounds
    width, height = int(np.ceil((X - x) / 30)), int(np.ceil((Y - y) / 30))
    bounds = [x, y, x + 30 * width, y + 30 * height]
    url = "https://imagery.geoplatform.gov/iipp/rest/services/Vegetation/USFS_EDW_NLCD_TCC_CONUS/ImageServer/exportImage"
    blob = request(
        "canopy",
        url,
        {
            "bbox": ",".join(map(str, bounds)),
            "bboxSR": 26911,
            "imageSR": 26911,
            "size": f"{width},{height}",
            "format": "tiff",
            "pixelType": "U8",
            "interpolation": "RSP_NearestNeighbor",
            "time": "1719792000000",
            "renderingRule": json.dumps({"rasterFunction": "None"}),
            "f": "image",
        },
    )
    with MemoryFile(blob) as mem, mem.open() as ds:
        assert ds.crs.to_epsg() == 26911
        for row, val in zip(table, ds.sample(coords)):
            row.append(int(val[0]) if val[0] <= 100 else None)
    (D / "cells.json").write_text(json.dumps(table, separators=(",", ":")) + "\n")
    summary = []
    for start in range(0, 530, 100):
        a = np.asarray([r for r in table if start <= r[4] < start + 100], dtype=float)
        row = {
            "start_m": start,
            "end_m": min(
                start + 100, max(old.lines["descent"].length, max(r[4] for r in table))
            ),
            "area_m2": len(a),
        }
        if len(a):

            def stats(k, a=a):
                return [float(f(a[:, k])) for f in (np.nanmin, np.nanmean, np.nanmax)]

            row.update(
                slope_deg=stats(5),
                aspect_mean_deg=float(
                    np.angle(np.mean(np.exp(1j * np.deg2rad(a[:, 6]))), deg=True) % 360
                ),
                source_to_entry_m=[
                    float(f(a[:, 7] - a[:, 8])) for f in (np.min, np.mean, np.max)
                ],
                source_to_descent_m=stats(10),
                canopy_pct=stats(11),
            )
        summary.append(row)
    put("segments", summary)


def osm():
    import xml.etree.ElementTree as et

    out = []
    for n in read(D / "candidates.json"):
        if n["summit"] not in [
            "Mount Ruth",
            "Columbia Hill",
            "Red Mountain",
            "Rock Creek Butte",
            "Elkhorn Peak",
        ]:
            continue
        x, y = n["point"]
        raw = request(
            "OSM " + n["summit"],
            "https://api.openstreetmap.org/api/0.6/map",
            {"bbox": f"{x - 0.003},{y - 0.003},{x + 0.003},{y + 0.003}"},
        )
        if not raw:
            continue
        for node in et.fromstring(raw).findall("node"):
            tags = {v.attrib["k"]: v.attrib["v"] for v in node.findall("tag")}
            if tags.get("natural") == "peak":
                out.append(
                    {
                        "id": node.attrib["id"],
                        "name": tags.get("name"),
                        "elevation": tags.get("ele"),
                        "point": [float(node.attrib[k]) for k in ("lon", "lat")],
                    }
                )
        trim(out)


def media(name="Mount Ruth"):
    from bs4 import BeautifulSoup

    q = name + " Oregon Elkhorn"
    results = {}
    for tag, u, args in [
        (
            "Commons",
            "https://commons.wikimedia.org/w/api.php",
            {
                "action": "query",
                "generator": "search",
                "gsrsearch": '"' + name + '" Oregon',
                "gsrnamespace": 6,
                "format": "json",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": 500,
            },
        ),
        (
            "Openverse",
            "https://api.openverse.org/v1/images/",
            {"q": q, "source": "flickr", "page_size": 20},
        ),
        ("Peakbagger", "https://www.peakbagger.com/search.aspx", {"tid": name}),
        ("SummitPost", "https://www.summitpost.org/search", {"query": q}),
        (
            "Flickr",
            "https://www.flickr.com/search/",
            {"text": q, "license": "4,5,6,9,10"},
        ),
        ("USGS", "https://www.usgs.gov/search", {"keywords": q}),
        ("USFS", "https://www.fs.usda.gov/search", {"search": q}),
        (
            "Wikimedia title",
            "https://commons.wikimedia.org/wiki/Category:"
            + name.replace(" ", "_")
            + "_(Oregon)",
            {},
        ),
        (
            "Wikipedia",
            "https://en.wikipedia.org/wiki/" + name.replace(" ", "_") + "_(Oregon)",
            {},
        ),
    ]:
        raw = request(tag + " " + name, u, args)
        results[tag] = "unknown"
        if raw:
            (W / (tag + "-" + name)).write_bytes(raw)
            if tag in ["Commons", "Openverse"]:
                d = json.loads(raw)
                print(tag, list(d), str(d.get("error", {}))[:110])
                if "error" not in d:
                    results[tag] = len(
                        d.get("results", d.get("query", {}).get("pages", {}))
                    )
            else:
                page = BeautifulSoup(raw, "html.parser")
                print(
                    tag,
                    str(page.title)[:120],
                    [
                        (v.get_text(strip=True)[:40], v["href"][:85])
                        for v in page.select("a[href]")
                        if "ruth" in v.get_text().lower()
                    ][:4],
                )
                results[tag] = "no verified match in response"
        put("photo-" + name.replace(" ", "-"), results)


def morephotos():
    import re

    from bs4 import BeautifulSoup

    n = read(D / "profiles.json")["peak"]
    lon, lat = n["point"]
    for tag, u, p in [
        (
            "Commons geosearch",
            "https://commons.wikimedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "generator": "geosearch",
                "ggscoord": f"{lat}|{lon}",
                "ggsradius": 7500,
                "ggsnamespace": 6,
                "ggslimit": 100,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": 500,
            },
        ),
        (
            "Flickr variant",
            "https://www.flickr.com/search/",
            {"text": '"Mt Ruth" Oregon', "license": "4,5,6,9,10"},
        ),
        (
            "Flickr area",
            "https://www.flickr.com/search/",
            {"text": "Elkhorn Mountains Oregon", "license": "4,5,6,9,10"},
        ),
        (
            "Flickr named",
            "https://www.flickr.com/search/",
            {"text": '"Mount Ruth" Oregon', "license": "4,5,6,9,10"},
        ),
        ("Geograph", "https://www.oregonhikers.org/field_guide/Mount_Ruth", {}),
        ("BLM media", "https://www.blm.gov/search", {"search": "Mount Ruth Oregon"}),
        (
            "US National Archives",
            "https://catalog.archives.gov/search",
            {"q": '"Mount Ruth" Oregon'},
        ),
    ]:
        raw = request(tag, u, p)
        if not raw:
            continue
        (W / tag).write_bytes(raw)
        if tag.startswith("Commons"):
            data = json.loads(raw)
            print(
                str(data.get("error"))[:110],
                [v["title"] for v in data.get("query", {}).get("pages", {}).values()][
                    :25
                ],
            )
        else:
            soup = BeautifulSoup(raw, "html.parser")
            print(
                tag,
                len(soup.select('a[href*="/photos/"]')),
                re.findall(r".{0,25}Ruth.{0,30}", soup.get_text(" ", strip=True))[:5],
            )


def title():
    s = "OR330080S0370E0SN280"
    params = read(old.D / "patents.json")[s]["search"]
    assert params["sections"] == "28" and not any(
        v["tag"] == "GLO corrected" for v in read(D / "requests.json")
    )
    raw = request(
        "GLO corrected", "https://glorecords.blm.gov/Api/Patent/Search", params
    )
    put(
        "glo",
        {
            "section": s,
            "search": params,
            "status": read(D / "requests.json")[-1]["status"],
            "reservations": "unknown",
        },
    )
    if raw:
        print("Response bytes", len(raw))
    with patch.multiple(old, D=D, get=request):
        old.title()


def public():
    import re

    from bs4 import BeautifulSoup

    out = {}
    org = "https://services3.arcgis.com/QNL6ESLaMOiSE2DQ/arcgis/rest/services"
    data = json.loads(request("county services", org, {"f": "json"}) or "{}")
    out["county"] = (
        [
            v["name"]
            for v in data["services"]
            if re.search(
                "plow|snow|road|easement|right.of.way", v["name"], re.IGNORECASE
            )
        ]
        if "services" in data
        else "unknown"
    )
    for tag, q in [
        ("exchange", 'owner:USFSEnterpriseAuthoritative "Land Exchange"'),
        ("OSV", '"Wallowa-Whitman" "over snow"'),
        ("road", "orgid:QNL6ESLaMOiSE2DQ (road OR easement OR snow)"),
        ("winter", '"Oregon" AND "winter service" AND ODOT'),
    ]:
        data = json.loads(
            request(
                tag,
                "https://www.arcgis.com/sharing/rest/search",
                {"q": q, "num": 100, "f": "json"},
            )
            or "{}"
        )
        out[tag] = (
            [[v["title"], v["id"]] for v in data.get("results", [])][:10]
            if "results" in data
            else "unknown"
        )
    print(out)
    put("catalog", out)
    for tag, u in [
        ("county policy", "https://www.bakercountyor.gov/road/road.html"),
        ("ODOT winter", "https://www.oregon.gov/odot/maintenance/pages/index.aspx"),
    ]:
        html = BeautifulSoup(request(tag, u) or b"", "html.parser")
        print(
            [
                a["href"]
                for a in html.select("a[href]")
                if re.search("map|pdf|snow|winter|ice", a["href"], re.IGNORECASE)
            ][:20]
        )
        print(
            re.findall(
                ".{0,35}snow.{0,95}", " ".join(html.stripped_strings), re.IGNORECASE
            )[:6]
        )


def roads():
    chain = read(old.D / "access.json")
    near = read(old.D / "inventory.json")
    segments = [
        {"m": near["nearest_m"], "line": near["gap"], "kind": "independent ODOT gap"}
    ] + chain["segments"]
    lines = [transform(old.xy, sh.LineString(v["line"])) for v in segments]
    area = transform(old.ll, sh.union_all(lines).buffer(110))
    od = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer/"
    ed = "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_"
    for tag, path, fields in [
        ("inventory", od + "164", "ROADMGR,ROADOWNER"),
        ("maintenance", od + "310", "*"),
        ("district", od + "225", "*"),
        ("EDW", ed + "RoadBasic_01/MapServer/0", "*"),
        ("MVUM", ed + "MVUM_01/MapServer/1", "*"),
    ]:
        data = json.loads(
            request(
                tag,
                path + "/query",
                dict(
                    **old.box(area, 4326),
                    where="1=1",
                    outFields=fields,
                    outSR=4326,
                    f="geojson",
                ),
            )
            or "{}"
        )
        ok = (
            "features" in data
            and not data.get("exceededTransferLimit")
            and not data.get("properties", {}).get("exceededTransferLimit")
        )
        if ok and data["features"]:
            print(tag, list(data["features"][0]["properties"]))
        for seg, line in zip(segments, lines):
            seg.update(
                road_of_record="unknown",
                winter="unknown",
                public_right_found=False,
                right="no_record_found",
            )
            seg[tag] = "unknown"
            if not ok:
                continue
            hits = []
            for f in data["features"]:
                if not f["geometry"]:
                    continue
                g = transform(old.xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
                if line.distance(g) > 20:
                    continue
                p = f["properties"]
                hits.append(
                    {
                        "near_m": line.intersection(g.buffer(20)).length,
                        "agency": old.agency_class(p),
                        "attributes": {
                            k: v
                            for k, v in p.items()
                            if k.upper()
                            in [
                                "DISTRICT",
                                "DIST_NO",
                                "DISTRICT_NO",
                                "SECTION",
                                "SECTION_NO",
                                "MAINT_SEC",
                                "MAINT_DIST",
                                "JURISDICTION",
                                "OPER_MAINT_LEVEL",
                                "PASSENGERVEHICLE_DATESOPEN",
                                "PASSENGERVEHICLE",
                                "ID",
                                "UNIT",
                                "UNIT_NO",
                            ]
                        },
                    }
                )
            seg[tag] = hits
        put("winter", {"odot": segments[0], "tiger": segments[1:]})


def sale():
    with patch.object(old, "get", request):
        listing()


def listing():
    with patch.object(
        e,
        "get",
        lambda u, tag, params: json.loads(request("listing geometry", u, params)),
    ):
        features = e.query(
            e.CODE,
            "FID,MapTaxlot",
            sh.union_all(
                [transform(fs.xy, transform(old.ll, p)) for p in old.parts.values()]
            ).bounds,
        )
    lookup = {}
    for f in features:
        if not f["geometry"]:
            continue
        p = sh.make_valid(sh.geometry.shape(f["geometry"]))
        for i, w in read(W / "geometry41001").items():
            if p.equals(sh.from_wkb(w)):
                assert i not in lookup
                lookup[i] = f["properties"]["MapTaxlot"]
    print("matched", len(lookup))
    out = {}
    import re

    from bs4 import BeautifulSoup

    for u in [
        "https://rmlscentral.com/",
        "https://www.sumpteroregonrealestate.com/",
        "https://www.zillow.com/baker-county-or/land/",
        "https://www.realtor.com/realestateandhomes-search/Baker-County_OR/type-land",
    ]:
        b = request("listing", u)
        out[u] = "unknown"
        if not b or set(lookup) != set(old.parts):
            continue
        text = BeautifulSoup(b, "html.parser").get_text(" ", strip=True)
        if len(text) < 600:
            continue
        out[u] = {
            "checked": len(lookup),
            "characters": len(text),
            "exact_hits": [
                i
                for i, v in lookup.items()
                if re.search(
                    r"(?<![a-zA-Z0-9])" + re.escape(v) + r"(?![a-zA-Z0-9])",
                    text,
                    re.IGNORECASE,
                )
            ],
        }
    put("sale", out)


def trim(rows):
    from pyproj import Geod

    g = Geod(ellps="WGS84")
    put(
        "osm",
        list(
            {
                v["id"]: v
                for v in rows
                if any(
                    n["summit"] == v["name"]
                    and g.inv(*n["point"], *v["point"])[2] < 100
                    for n in read(D / "candidates.json")
                )
            }.values()
        ),
    )


def service():
    root = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer"
    d = json.loads(request("ODOT layers", root, {"f": "json"}) or "{}")
    print(
        [
            (v["id"], v["name"])
            for v in d.get("layers", [])
            if any(k in v["name"].lower() for k in ("maint", "snow", "winter", "ice "))
        ]
    )
    for tag, q in [
        ("forest exchanges", '"land exchanges" AND (USFS OR "Forest Service")'),
        ("forest vehicle", '"Wallowa Whitman" AND MVUM'),
        ("OSV maps", '"Wallowa Whitman" AND snowmobile'),
    ]:
        data = json.loads(
            request(
                tag,
                "https://www.arcgis.com/sharing/rest/search",
                {"q": q, "num": 100, "f": "json"},
            )
            or "{}"
        )
        rows = [[v["title"], v["id"]] for v in data.get("results", [])][:12]
        print(tag, rows)
        put(
            tag.replace(" ", "-"),
            {
                "query": q,
                "total": data.get("total"),
                "local": [v for v in rows if "wallowa" in v[0].lower()],
            },
        )


def unit():
    u = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer/310"
    md = json.loads(request("units metadata", u, {"f": "json"}))
    print(md.get("geometryType"), [v["name"] for v in md.get("fields", [])])
    chain = read(D / "winter.json")
    for v in [chain["odot"], *chain["tiger"]]:
        v["jurisdiction"] = "unknown"
        geom = sh.LineString(v["line"])
        d = json.loads(
            request(
                "unit locate",
                u + "/query",
                {
                    "f": "json",
                    "where": "1=1",
                    "geometry": json.dumps({"paths": [list(geom.coords)]}),
                    "geometryType": "esriGeometryPolyline",
                    "inSR": 4326,
                    "returnGeometry": "false",
                    "outFields": "*",
                },
            )
            or "{}"
        )
        print(d.get("error"), len(d.get("features", [])))
        if "features" not in d:
            break
        v["maintenance"] = [
            {
                k: x
                for k, x in f["attributes"].items()
                if k.upper()
                in (
                    "UNIT",
                    "UNIT_NO",
                    "UNIT_ID",
                    "MAINT_UNIT",
                    "MAINT_DIST",
                    "DISTRICT",
                    "MAINT_SECT",
                    "OBJECTID",
                )
            }
            for f in d["features"]
        ]
        put("winter", chain)


def units_bbox():
    chain = read(D / "winter.json")
    segs = [chain["odot"], *chain["tiger"]]
    paths = [sh.LineString(v["line"]) for v in segs]
    url = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer/310/query"
    data = json.loads(
        request(
            "maintenance extent",
            url,
            dict(
                **old.box(sh.union_all(paths).buffer(0.002), 4326),
                f="json",
                outFields="UNIT,HWYNUMB",
                outSR=26911,
                where="1=1",
                returnGeometry="true",
            ),
        )
        or "{}"
    )
    print(data.get("error"), len(data.get("features", [])))
    if "features" not in data or data.get("exceededTransferLimit"):
        return
    for v, line in zip(segs, paths):
        v["maintenance"] = []
        v["jurisdiction"] = "unknown"
        for row in data["features"]:
            g = sh.MultiLineString(row["geometry"]["paths"])
            dist = transform(old.xy, line).distance(g)
            if dist <= 20:
                v["maintenance"].append(dict(distance_m=dist, **row["attributes"]))
        print(v["maintenance"])
    put("winter", chain)


def maxima():
    rows = {}
    for k in old.keys:
        with patch.object(b, "W", W):
            z, t, p, m = b.crop(b.union(b.shapes(), k.split("-")))
            assert hashlib.sha256(z[m].tobytes()).hexdigest() == old.load(k)["sha256"]
            i, j = np.where(m & (z == z[m].max()))
            assert len(i) == 1
            pt = t * (j[0] + 0.5, i[0] + 0.5)
            assert p.contains(sh.Point(pt)) and list(pt) == read(D / "high.json")["xy"]
            rows[k] = {"xy": pt, "elevation_m": float(z[m].max()), "inside": True}
    put("maxima", rows)


def publish():
    def get(k):
        return read(D / (k + ".json"))

    summit = get("profiles")["peak"]
    (node,) = [v for v in get("osm") if v["name"] == summit["summit"]]
    peak = {
        "stage": "prepared (not yet reported)",
        "native_high_cell": get("high"),
        "peak": dict(**summit, elevation_m=float(node["elevation"]), osm=node["id"]),
        "association": "possible",
        "status": "unknown",
        "photos": [],
        "basis": "From the native high cell at 44.847962°, −118.188805° (2,437.36 m). Nearest uphill GNIS summit with a clear modeled profile. Elevation from OpenStreetMap.",
        "reason": "Columbia Hill is closer. Its 0.20 m modeled obstruction is below terrain precision. Visibility remains uncertain. Photo searches returned errors.",
    }
    (old.REPORT / "peak.json").write_text(
        json.dumps(peak, indent=2, ensure_ascii=False) + "\n"
    )
    path = old.REPORT / "evidence.json"
    report = read(path)
    report.update(
        peak=peak,
        sourceSegments=get("segments"),
        followup={
            k: get(k)
            for k in (
                "winter",
                "requests",
                "overlays",
                "catalog",
                "exchange-index",
                "sale",
                "glo",
                "profiles",
                "photo-Mount-Ruth",
            )
        },
    )
    path.write_text(
        json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n"
    )


def exchanges():
    query = '"Wallowa-Whitman" AND ("land exchange" OR "land exchanges")'
    raw = request(
        "Wallowa-Whitman exchange index",
        "https://www.arcgis.com/sharing/rest/search",
        {"q": query, "num": 100, "f": "json"},
    )
    data = json.loads(raw or "{}")
    print(data.get("total"), [v["title"] for v in data.get("results", [])][:10])
    put(
        "exchange-index",
        {
            "query": query,
            "total": data.get("total"),
            "items": [v["id"] for v in data.get("results", [])],
        },
    )
