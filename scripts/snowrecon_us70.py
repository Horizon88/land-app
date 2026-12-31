"""Utah exact sets and Idaho R0 first, report only."""

import gzip
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import fiona
import numpy as np
import rasterio as rio
import requests
import snowrecon_fs_edge_id_counties as adapter
import snowrecon_lidar69 as a
import snowrecon_rank_nw as nw
import snowrecon_us_gates as us
import snowrecon_ut63 as ut
import snowrecon_ut_blocks_finish as uf
import snowrecon_weber_screen as web
from rasterio.merge import merge
from scipy import ndimage
from scipy.spatial import cKDTree
from snowrecon_ut63 import W, n, prev, read, save, sh, transform, u

SOURCE_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    RuntimeError,
    AssertionError,
    requests.RequestException,
)
OUT = a.D / "us70"
UT = read(a.OUT / "index.json")["utah"]["sites"]
EPA = "https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/EPA_Level_III_Ecoregions/FeatureServer/0/query"


def init():
    prev.configure()
    OUT.mkdir(exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")


def epa():
    r = u.get(
        EPA,
        f="geojson",
        where="UPPER(NA_L3NAME) LIKE '%SNAKE%'",
        outFields="NA_L3NAME",
        outSR=4326,
    )
    (W / "snake").write_bytes(r.content)


def qualifies(f):
    return (
        f["n"] >= 6
        and f["r2"] is not None
        and f["r2"] >= 0.4
        and f["floor_m"] is not None
    )


def rows():
    tables = {
        r["snowrecon_id"]: r
        for tab in ["utah/index", "plateaus/index", "rich/plots", "fs-edge/ut"]
        for r in read(a.D / (tab + ".json"))["rows"]
    }
    for v in UT:
        r = tables[v["id"]]
        f = a.fit(r)
        assert all(f[k] == v[k] for k in f)
        county = (
            r["lots"][0].split(":")[0]
            if "lots" in r
            else v["id"].split("UT-")[1].split("-")[0].title()
        )
        lots = [i.split(":")[-1] for i in r.get("lots", r["parcel"].split(" + "))]
        yield dict(v, county=county, lots=lots, qualifies=qualifies(f))


def reason(ex):
    return (
        "HTTP " + str(ex.response.status_code)
        if isinstance(ex, requests.HTTPError)
        else type(ex).__name__
    )


def ugrc(r):
    ids = r["lots"]
    url = n.w.URLS["UT-" + r["county"]]
    fields = ["PARCEL_ID", "OWN_TYPE"]
    path = W / str(r["rank"])
    if path.exists():
        return

    def query(**kw):
        data = u.clean_request(
            url,
            f="geojson",
            outFields=",".join(fields),
            outSR=4326,
            geometryPrecision=9,
            **kw,
        )
        return [
            (j["properties"], sh.make_valid(sh.geometry.shape(j["geometry"])))
            for j in data["features"]
            if j.get("geometry")
        ]

    try:
        seed = query(where="PARCEL_ID IN ('" + "','".join(ids) + "')")
        if {v["PARCEL_ID"] for v, p in seed} != set(ids):
            raise LookupError()
        g = sh.union_all([p for v, p in seed])
        hits = query(
            where="1=1",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, g.buffer(0.0001).bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
        pieces = defaultdict(list)
        for v, p in hits:
            if p.intersects(g):
                pieces[v["PARCEL_ID"]].append((v, p))
        assert set(ids) <= pieces.keys()
        d = {}
        for idx, (i, parts) in enumerate(pieces.items()):
            props = [v for v, p in parts]
            poly = sh.union_all([p for v, p in parts])
            d[i or "unkeyed"] = {
                "geometry": sh.geometry.mapping(poly),
                "private": all(v["OWN_TYPE"] == "Private" for v in props),
                "built": any(
                    (v.get("HOUSE_CNT") or 0) > 0 or (v.get("BLDG_SQFT") or 0) > 0
                    for v in props
                )
                or None,
                "market": max([v.get("TOTAL_MKT_VALUE") or 0 for v in props]) or None,
            }
        save(path, d)
        print(r["rank"], len(d), flush=True)
    except SOURCE_ERRORS as exc:
        print(r["rank"], reason(exc), flush=True)
        save(W / (path.name + ".error"), {"host": url, "error": reason(exc)})


def utgeo():
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(ugrc, [r for r in read(W / "rows") if r["qualifies"]]))


CACHE = Path.home() / ".cache/snowrecon/us"


def counties():
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as f:
        return {
            r.properties["NAME"]: sh.geometry.shape(r.geometry)
            for r in f
            if r.properties["STATEFP"] == "16"
        }


def unit(latlon):
    y, x = np.radians(np.array(latlon).T)
    return np.column_stack([np.cos(y) * np.cos(x), np.cos(y) * np.sin(x), np.sin(y)])


def region():
    g = sh.union_all(list(counties().values()))
    (plain,) = read(W / "snake")["features"]
    assert plain["properties"]["NA_L3NAME"] == "Snake River Plain"
    parts = sh.get_parts(g.difference(sh.geometry.shape(plain["geometry"])))
    return max(parts, key=lambda p: p.area)


def mask():
    p = transform(a.project(4326, 5070), region())
    x, y, X, Y = p.bounds
    nodes = (
        np.mgrid[
            np.ceil(x / 2000) * 2000 : X : 2000, np.ceil(y / 2000) * 2000 : Y : 2000
        ]
        .reshape(2, -1)
        .T
    )
    sh.prepare(p)
    nodes = nodes[sh.contains_xy(p, *nodes.T)]
    lon, lat = a.project(5070, 4326)(*nodes.T)
    with patch.object(us.sl, "fetch", lambda key, url: (us.sl.CACHE / key).read_text()):
        inv = us.inventory()
        ids = sorted(inv)
        hits = cKDTree(unit([inv[i][2] for i in ids])).query_ball_point(
            unit(list(zip(lat, lon))), 2 * np.sin(30 / 6371), return_sorted=True
        )
        stations = {
            i: us.annual(ids[i]) for i in sorted({i for group in hits for i in group})
        }
    stations = {i: v for i, v in stations.items() if v}
    assert all(
        v["ghcn_id"].startswith("USS") and ids[i].endswith(":SNTL")
        for i, v in stations.items()
    )
    fits = {}
    records = []
    keep = []
    for pt, ls in zip(nodes, hits):
        key = tuple(i for i in ls if i in stations)
        if key not in fits:
            f = us.fitted([stations[i] for i in key])
            fits[key] = {k: f[k] for k in ["n", "r2", "floor_m"]}
        fit = fits[key]
        records.append(
            [int(pt[0]), int(pt[1]), len(key), fit["r2"], fit["floor_m"], key]
        )
        if qualifies(fit):
            keep.append(pt)
    poly = sh.Polygon()
    if keep:
        xx, yy = np.array(keep).T
        poly = sh.coverage_union_all(
            sh.box(xx - 1000, yy - 1000, xx + 1000, yy + 1000)
        ).intersection(p)
    save(
        OUT / "nodes.json",
        {
            "crs": 5070,
            "step_m": 2000,
            "fields": ["x", "y", "n", "r2", "floor_m", "station_indices"],
            "stations": {
                i: {
                    "id": ids[i],
                    "ghcn_id": v["ghcn_id"],
                    "elev_m": v["elev_m"],
                    "snow_days": v["snow_days"],
                    "latlon": inv[ids[i]][2],
                }
                for i, v in stations.items()
            },
            "nodes": records,
            "qualified": len(keep),
            "source": EPA,
            "hash": hashlib.sha256((W / "snake").read_bytes()).hexdigest(),
        },
    )
    save(
        OUT / "mask.geojson",
        sh.geometry.mapping(transform(a.project(5070, 4326), poly)),
    )
    print(len(nodes), len(keep), poly.area, len(stations))


def ledgers():
    return {
        v["rank"]: read(W / str(v["rank"]))
        for v in read(W / "rows")
        if v["qualifies"] and (W / str(v["rank"])).exists()
    }


def checks():
    d = ledgers()
    results = {}

    def test(county):
        ids = sorted(
            {
                k
                for r in read(W / "rows")
                if r["county"] == county
                for k, v in d.get(r["rank"], {}).items()
                if v["private"] and k != "unkeyed"
            }
        )
        result = {k: {} for k in ids}
        results[county] = {"lots": result}
        try:
            fields = [
                "PARCEL_ID",
                "HOUSE_CNT",
                "TOTAL_MKT_VALUE",
                "BLDG_SQFT",
                "SUBDIV_NAME",
            ]
            for v in ut.attrs(ut.lf.sources("UT", county)[0], fields, ut.clause(ids)):
                r = result[v["PARCEL_ID"]]
                value = v["TOTAL_MKT_VALUE"]
                plat = v["SUBDIV_NAME"] or ""
                r.update(
                    market=value,
                    high_value=value >= 1000000 if value is not None else None,
                    built=bool(v["HOUSE_CNT"] or v["BLDG_SQFT"])
                    if v["HOUSE_CNT"] is not None or v["BLDG_SQFT"] is not None
                    else None,
                    has_plat=bool(plat.strip()),
                    plat_match=any(term.upper() in plat.upper() for term in web.TERMS),
                )
        except SOURCE_ERRORS as exc:
            results[county]["lir_error"] = reason(exc)
        if county in ["Weber", "Rich"]:
            code = "ZONE_CODE" if county == "Weber" else "Class"
            for r in read(W / "rows"):
                if r["county"] != county or r["rank"] not in d:
                    continue
                lots = {
                    k: sh.geometry.shape(v["geometry"])
                    for k, v in d[r["rank"]].items()
                    if k in ids
                }
                try:
                    g = sh.union_all(list(lots.values()))
                    rows = ut.f.raw(ut.ZONES[county], [code], g.bounds)
                    for i, q in lots.items():
                        result[i]["zones"] = [
                            v[code] for v, p in rows if p.intersection(q).area > 0
                        ]
                except SOURCE_ERRORS as exc:
                    results[county]["zone_error"] = reason(exc)
        if county == "Wasatch":
            try:
                ut.fetch(ut.SERVICES[0], f="json")
            except SOURCE_ERRORS as exc:
                results[county]["zone_error"] = reason(exc)
        save(W / (county + ".checks"), results[county])
        print(
            county,
            len(ids),
            results[county].get("lir_error"),
            results[county].get("zone_error"),
            flush=True,
        )

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(test, sorted({r["county"] for r in ut_rows()})))


def qualified_rows():
    return [row for row in ut_rows() if row["qualifies"]]


def ut_rows():
    return read(W / "rows")


def identities():
    import csv
    import io

    for state in ["ut", "id"]:
        try:
            irs = [
                (
                    n.ob.normalize(x["NAME"]),
                    ut.tuple_key(x["STREET"], x["CITY"] + " " + x["STATE"], x["ZIP"]),
                )
                for x in csv.DictReader(
                    io.StringIO(
                        u.get(ut.IRS.replace("_ut.", f"_{state}.")).content.decode(
                            "latin1"
                        )
                    )
                )
                if x["SUBSECTION"].zfill(2) == "07" or x["NTEE_CD"].startswith("N68")
            ]
            save(W / (state + ".irs"), len(irs))
            if state == "ut":
                refs = irs
        except SOURCE_ERRORS as exc:
            save(W / (state + ".irs"), reason(exc))
            if state == "ut":
                refs = []
    d = ledgers()
    for county in ["Cache", "Weber", "Morgan", "Rich", "Wasatch", "Emery"]:
        ids = sorted(
            {
                k
                for r in ut_rows()
                if r["county"] == county
                for k, v in d.get(r["rank"], {}).items()
                if v["private"] and k != "unkeyed"
            }
        )
        names = {}
        checks = {}
        try:
            if county == "Weber":
                fields = [
                    "PARCEL_ID",
                    "NAME_ONE",
                    "STREET",
                    "CITY_STATE",
                    "ZIPCODE",
                    "SUBDIVISIO",
                    "NUM_RES_IMPS",
                    "NUM_COM_IMPS",
                ]
                for v in ut.attrs(ut.f.ASSESSOR, fields, ut.clause(ids)):
                    i = v["PARCEL_ID"]
                    names[i] = v["NAME_ONE"]
                    checks[i] = {
                        "irs": ut.comparison(
                            (
                                n.ob.normalize(names[i]),
                                ut.tuple_key(
                                    v["STREET"], v["CITY_STATE"], v["ZIPCODE"]
                                ),
                            ),
                            refs,
                        )
                        if refs
                        else None,
                        "improvements": bool(v["NUM_RES_IMPS"] or v["NUM_COM_IMPS"]),
                    }
                with ThreadPoolExecutor(4) as pool:
                    controls = sorted(set.union(*pool.map(web.controls, web.TERMS)))
                    pairs = list(pool.map(web.identity, controls))
                    for i, record in zip(ids, pool.map(web.identity, ids)):
                        checks.setdefault(i, {})["county"] = ut.comparison(
                            record, pairs
                        )
                        if record[0]:
                            names[i] = record[0]
            elif county in u.dd.SOURCES:
                with patch.object(
                    u.dd, "public", lambda url, **params: u.get(url, **params).content
                ):
                    names = u.dd.identities(county, ids)
            status = "checked" if names else "no comparable public field"
        except SOURCE_ERRORS as exc:
            status = reason(exc)
        mapping = u.blocks(ids, names)
        for i, v in checks.items():
            mapping[i].update(v)
        for i, v in mapping.items():
            if not v.get("irs") and refs and names.get(i):
                v["irs_record_match"] = ut.comparison(
                    (n.ob.normalize(names[i]), None), refs
                )["record_match"]
        save(W / (county + ".blocks"), {"status": status, "lots": mapping})
        print(county, status, len(names), flush=True)


edge = adapter.e


def idmask():
    return transform(edge.xy, sh.geometry.shape(read(OUT / "mask.geojson")))


def paths():
    mask = idmask()
    if mask.is_empty:
        return
    g, _own, mgr = edge.pad("id")
    t = sh.STRtree(sh.get_parts(g[np.isin(mgr, ["USFS", "BLM"])]))
    for county, q in counties().items():
        box = transform(edge.xy, q).intersection(mask)
        if box.is_empty:
            continue
        dest = W / (county + ".edge")
        if dest.exists():
            continue
        lines = []
        for comp in sh.get_parts(box):
            if not comp.area:
                continue
            forest = edge.clip(t, comp.envelope.buffer(10))
            lines.extend(
                v
                for v in sh.get_parts(comp.intersection(forest.boundary))
                if v.geom_type == "LineString" and v.length > 0
            )
        line = sh.MultiLineString(lines)
        dest.write_bytes(line.wkb)
        print(county, round(line.length), sh.get_num_coordinates(line), flush=True)


def post(url, **kw):
    u.disk_sample()
    with requests.post(
        url + "/query",
        data={"f": "json", "where": "1=1", **kw},
        stream=True,
        timeout=45,
    ) as resp:
        resp.raise_for_status()
        b = bytearray()
        for block in resp.iter_content(65536):
            n.locked_reserve(len(block))
            b.extend(block)
        data = json.loads(b)
        if data.get("error") or data.get("exceededTransferLimit"):
            raise ValueError("incomplete")
        return data


def source(c):
    return adapter.SERVICES.get(c, adapter.STATE)


def inventory(path):
    c = path.stem
    out = W / (c + ".ids")
    if out.exists():
        return
    line = sh.from_wkb(path.read_bytes())
    ids = set()
    failures = []
    url = source(c)[0]
    for j, batch in enumerate(edge.batches(line.simplify(0.25), 1800)):
        args = {
            "geometry": json.dumps(
                {"paths": batch, "spatialReference": {"wkid": 5070}},
                separators=(",", ":"),
            ),
            "geometryType": "esriGeometryPolyline",
            "inSR": 5070,
            "spatialRel": "esriSpatialRelIntersects",
            "distance": 5.26,
            "units": "esriSRUnit_Meter",
            "returnIdsOnly": "true",
        }
        try:
            result = post(url, **args)
            ids.update(result["objectIds"] or [])
        except SOURCE_ERRORS as exc:
            failures.append({"batch": j, "error": reason(exc)})
            if isinstance(
                exc,
                (
                    requests.HTTPError,
                    requests.exceptions.SSLError,
                    requests.exceptions.ConnectionError,
                ),
            ):
                break
    save(
        out,
        {
            "county": c,
            "url": url,
            "edge_m": line.length,
            "ids": sorted(ids),
            "failures": failures,
        },
    )
    print(c, len(ids), failures[:2], flush=True)


def inventory_all():
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(inventory, sorted(W.glob("*.edge"))))


def footprints():
    cache = Path.home() / ".cache/snowrecon"
    areas = {}
    shapes = []
    hashes = {}
    box = sh.box(-126, 34, -108, 51)
    for key in ("ski_areas", "runs", "lifts"):
        path = (
            next((cache / "openskimap").glob("78b31b*.geojson"))
            if key == "ski_areas"
            else cache / "honshu-retry" / (key + ".geojson")
        )
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for line in stream:
                sha.update(line)
                if not line.startswith(b'{"geometry"'):
                    continue
                feature = json.loads(line.strip().rstrip(b","))
                p = feature["properties"]
                if p["status"] != "operating":
                    continue
                if key == "ski_areas":
                    areas[p["id"]] = feature["geometry"]["type"] in (
                        "Polygon",
                        "MultiPolygon",
                    )
                    if not areas[p["id"]]:
                        continue
                else:
                    links = [v["properties"]["id"] for v in p["skiAreas"]]
                    if links and not any(areas.get(j) is False for j in links):
                        continue
                g = sh.force_2d(sh.geometry.shape(feature["geometry"]))
                if box.intersects(g):
                    shapes.append((sh.make_valid(g), key, p.get("uses")))
        hashes[key] = sha.hexdigest()
        assert hashes[key] == (
            "78b31b493ef19e989b8abe636200c9fbbb5afc99c92db530e4ac6ea3fd28c7f9"
            if key == "ski_areas"
            else "f9bc020ef387ee0c7312c2ee465ab9e088bad823dd61c46133c78ebd6498e377"
            if key == "runs"
            else "64de9acd7b46d3d484b28287d8634ff4a33114138926eb472d3694f34d50112f"
        )
    save(W / "pins", hashes)

    save(W / "shapes", [{"g": g.wkb_hex, "kind": k} for g, k, uses in shapes])


def operating(geo):
    data = read(W / "shapes")
    tree = sh.STRtree([sh.from_wkb(d["g"]) for d in data])
    out = {}
    for i, p in geo.items():
        proj = n.w.projector(p.centroid.x)[0]
        q = transform(proj, p)
        hits = []
        for j in tree.query(p.buffer(2).envelope):
            x = transform(proj, tree.geometries[j])
            shape = x if data[j]["kind"] == "ski_areas" else x.buffer(25)
            hits.append((shape.distance(q), shape.intersection(q).area))
        if hits:
            gap, area = min(hits, key=lambda v: (v[0], -v[1]))
            out[i] = {"gap_m": gap, "overlap_m2": area, "trigger": gap <= 5}
        else:
            out[i] = {"trigger": False, "gap_m": None}
    return out


def utop():
    save(
        W / "operating",
        operating(
            {
                i: sh.geometry.shape(v["geometry"])
                for d in ledgers().values()
                for i, v in d.items()
                if v["private"]
            }
        ),
    )


def object_rows(c, ids):
    state = c not in adapter.SERVICES
    fields = (
        "PARCEL_ID,County,PUBLIC_STD,OWNER1,OWNER2,VAL_TOTAL,VAL_IMPVTS"
        if state
        else adapter.fields(c)
    )
    for start in range(0, len(ids), 100):
        part = ids[start : start + 100]
        data = post(
            source(c)[0],
            f="geojson",
            objectIds=",".join(map(str, part)),
            outFields=fields,
            outSR=4326,
            geometryPrecision=9,
        )
        if len(data["features"]) != len(part):
            raise ValueError("partial")
        for f in data["features"]:
            a = f["properties"]
            if state:
                if (
                    str(a["County"]).replace(" ", "").lower()
                    != c.replace(" ", "").lower()
                ):
                    continue
                token = (
                    tuple(
                        t for k in ["OWNER1", "OWNER2"] if (t := n.ob.normalize(a[k]))
                    )
                    or None
                )
                public = bool(
                    a["PUBLIC_STD"] or token and adapter.PUBLIC.search(" ".join(token))
                )
                v = {
                    "pid": str(a["PARCEL_ID"] or "").strip(),
                    "public": public,
                    "geometry": f["geometry"],
                    "market": a["VAL_TOTAL"],
                    "improved": bool(a["VAL_IMPVTS"]),
                }
            else:
                v, token = adapter.sanitize(c, f)
                if c not in adapter.COMPARE:
                    token = None
            if not adapter.valid(v["pid"]):
                v["pid"] = ""
            yield v, token


def acquire(path):
    c = path.stem
    out = W / (c + ".safe")
    if out.exists():
        return
    d = read(path)
    mask = idmask()
    sh.prepare(mask)
    labels = {}
    safe = []
    counts = defaultdict(int)
    try:
        for v, t in object_rows(c, d["ids"]):
            if not v["geometry"] or not v["pid"]:
                counts["blank_or_invalid"] += 1
                continue
            poly = sh.make_valid(transform(edge.xy, sh.geometry.shape(v["geometry"])))
            if not mask.intersects(poly) or not poly.intersection(mask).area:
                counts["outside"] += 1
                continue
            if v["public"]:
                counts["public"] += 1
                continue
            token = t if t and any(t) else None
            block = labels.setdefault(token, len(labels) + 1) if token else None
            safe.append(
                {
                    "pid": v["pid"],
                    "geometry": v["geometry"],
                    "block": block,
                    "kind": u.dd.classify(token[0].upper()) if token else "unverified",
                    "market": v.get("market"),
                    "improved": v.get("improved"),
                }
            )
    except SOURCE_ERRORS as exc:
        counts["pending_retry"] = reason(exc)
    save(out, {"counts": counts, "rows": safe})
    print(c, len(safe), dict(counts), flush=True)


def acquire_all():
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(acquire, sorted(W.glob("*.ids"))))


def audit_ut(r):
    rank = r["rank"]
    county = r["county"]
    roots = r["lots"]
    d = read(W / str(rank))
    blocks = read(W / (county + ".blocks"))["lots"]
    ids = [
        i
        for i in d
        if i in roots
        or (
            blocks.get(i, {}).get("block")
            and any(blocks[i]["block"] == blocks.get(j, {}).get("block") for j in roots)
        )
    ]
    g = sh.union_all([sh.geometry.shape(d[i]["geometry"]) for i in ids])
    box = ",".join(map(str, g.buffer(0.0003).bounds))
    result = {}
    for name, url, key in [
        ("sma", u.dd.top.SMA, "ADMIN_AGENCY_CODE"),
        ("state", ut.f.c.SITLA, "agency"),
        ("ugrc", uf.UT, "TILE_INDEX,PATH"),
    ]:
        try:
            parts = u.clean_request(
                url,
                f="geojson",
                geometry=box,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="1=1",
                outSR=4326,
                outFields=key,
                returnGeometry=str(name != "ugrc").lower(),
            )["features"]
            if name == "ugrc":
                result[name] = sorted(
                    {
                        v["properties"]["TILE_INDEX"]
                        for v in parts
                        if "DEM" in str(v["properties"]["PATH"])
                    }
                )
            else:
                clip = sh.union_all(
                    [
                        sh.make_valid(sh.geometry.shape(v["geometry"])).intersection(
                            g.envelope.buffer(0.0003)
                        )
                        for v in parts
                        if v["properties"][key]
                        not in ["PVT", "Private", "PRIVATE", "P"]
                        and v["geometry"]
                    ]
                )
                result[name] = clip.wkb_hex
        except SOURCE_ERRORS as exc:
            result[name] = {"error": reason(exc), "host": url}
    save(W / f"{rank}.layers", result)
    print(
        rank,
        {k: v if isinstance(v, dict) else len(v) for k, v in result.items()},
        flush=True,
    )


def audit_all():
    with ThreadPoolExecutor(5) as pool:
        list(
            pool.map(
                audit_ut,
                [
                    r
                    for r in qualified_rows()
                    if not (W / f"{r['rank']}.layers").exists()
                ],
            )
        )


def tiger(g):
    dest = W / "roads"
    dest.mkdir(exist_ok=True)
    for code, (_, shape) in n.county_shapes().items():
        if not shape.intersects(g.envelope.buffer(0.025)):
            continue
        path = dest / f"tl_2025_{code}_roads.zip"
        if path.exists():
            continue
        if (CACHE / path.name).exists():
            path.symlink_to(CACHE / path.name)
        else:
            r = u.get("https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + path.name)
            path.write_bytes(r.content)
    with patch.object(n.w, "CACHE", dest):
        return n.roads(g, g.centroid.x)


def select(r):
    i = r["rank"]
    d = read(W / str(i))
    blocks = read(W / (r["county"] + ".blocks"))["lots"]
    roots = r["lots"]
    return {
        k: sh.geometry.shape(v["geometry"])
        for k, v in d.items()
        if k in roots
        or (
            blocks.get(k, {}).get("block")
            and any(blocks[k]["block"] == blocks.get(j, {}).get("block") for j in roots)
        )
    }


def catalog(k, g):
    path = W / (k + ".json")
    if path.exists():
        return
    box = ",".join(map(str, g.buffer(0.007).bounds))
    for limit in [100, 500]:
        try:
            data = u.get(
                n.audit.route.TNM,
                bbox=box,
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=limit,
                outputFormat="JSON",
            ).json()
            assert len(data["items"]) == data["total"]
            urls = [
                v["downloadURL"]
                for v in data["items"]
                if "/Elevation/1m/" in v["downloadURL"]
            ]
            assert len(urls) == data["total"]
            save(path, urls)
            print(k, len(urls), flush=True)
            return
        except SOURCE_ERRORS as ex:
            save(W / (k + ".err"), reason(ex))
            if isinstance(ex, requests.exceptions.SSLError) or reason(ex) in [
                "HTTP 403",
                "HTTP 401",
            ]:
                break


def catalog_ut():
    def job(r):
        g = sh.union_all(list(select(r).values()))
        catalog("UT" + str(r["rank"]), g)

    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                job,
                [
                    r
                    for r in qualified_rows()
                    if read(W / f"UT{r['rank']}.plan")["layouts"]
                ],
            )
        )


def planut():
    fee, nf, tribe = ut.b.layers()
    op = read(W / "operating")
    for r in qualified_rows():
        i = r["rank"]
        key = "UT" + str(i)
        county = r["county"]
        roots = r["lots"]
        d = read(W / str(i))
        layers = read(W / f"{i}.layers")
        info = read(W / (county + ".checks"))
        block = read(W / (county + ".blocks"))
        raw = {
            j: transform(edge.xy, sh.geometry.shape(x["geometry"]))
            for j, x in d.items()
        }
        region = sh.union_all([raw[k] for k in select(r)]).envelope.buffer(50)
        public = {"pad": edge.clip(fee, region)}
        for k in ["sma", "state"]:
            if isinstance(layers[k], str):
                public[k] = transform(edge.xy, sh.from_wkb(bytes.fromhex(layers[k])))
        forest = edge.clip(nf, region)
        lots = {}
        ledger = {}
        for j, p in raw.items():
            x = ledger[j] = dict(
                private=d[j]["private"],
                contacts={
                    k: prev.contact(p, raw[k])
                    for k in roots
                    if k != j and p.intersects(raw[k])
                },
                **block["lots"].get(j, {}),
                **info["lots"].get(j, {}),
            )
            if j not in select(r):
                x["reason"] = "public or different or unverified record"
                continue
            x.update(
                operating=op.get(j),
                tribal=bool(len(tribe.query(p, predicate="intersects"))),
                cuts={k: u.stats(p, v) for k, v in public.items()},
                forest_m=p.distance(forest) if not forest.is_empty else None,
            )
            x["blocked"] = bool(
                op.get(j, {}).get("trigger")
                or x.get("plat_match")
                or any(any((x.get(k) or {}).values()) for k in ["irs", "county"])
                or x.get("irs_record_match")
            )
            if not x["private"] or x["tribal"]:
                x["reason"] = "public or tribal"
            elif x["blocked"]:
                x["reason"] = "not a lead: resort or club land"
            elif len(public) < 3:
                x["reason"] = "boundary service pending"
            elif not ut.f.eligible(x):
                x["reason"] = "boundary review"
            else:
                x["reason"] = "parent" if j in roots else "same record"
                lots[j] = edge.polygon(
                    p.difference(sh.union_all(list(public.values())))
                )
        combos = ut.b.connected(lots, ledger, roots)
        for j in roots:
            if j in lots:
                combos.setdefault(
                    j, {"connected": True, "block": ledger[j].get("block")}
                )
        parent = n.key(roots)
        if all(j in lots for j in roots):
            combos.setdefault(
                parent,
                {
                    "connected": uf.connection(
                        roots, {j: sh.geometry.shape(d[j]["geometry"]) for j in roots}
                    )["connected"],
                    "block": None,
                },
            )
        for k, v in combos.items():
            g = sh.union_all(
                [sh.geometry.shape(d[j]["geometry"]) for j in k.split("+")]
            )
            v["fit"] = nw.snow(g)
            v["status"] = (
                "pending_lidar"
                if v["connected"] and qualifies(v["fit"])
                else "disconnected"
                if not v["connected"]
                else "no_floor"
            )
            if len(k.split("+")) > 3:
                v["status"] = "reserve"
        save(
            W / (key + ".plan"),
            {
                "contacts": ledger,
                "layouts": combos,
                "identity": block["status"],
                "ugrc": layers["ugrc"],
                "zones": info.get("zone_error"),
            },
        )
        save(
            W / (key + ".geo"),
            {"lots": {j: p.wkb_hex for j, p in lots.items()}, "nf": forest.wkb_hex},
        )
        print(key, len(combos), [(j, ledger[j]["reason"]) for j in roots], flush=True)


def fetch_grid(k):
    w = W / (k + ".work")
    w.mkdir(exist_ok=True)
    if not (w / "bytes").exists():
        (w / "bytes").symlink_to(W / "bytes")
    plan = read(W / (k + ".plan"))
    good = {
        i
        for key, v in plan["layouts"].items()
        if v["status"] == "pending_lidar"
        for i in key.split("+")
    }
    if not good:
        return
    geo = read(W / (k + ".geo"))["lots"]
    shapes = {
        i: {
            "geometry": sh.geometry.mapping(
                transform(edge.ll, sh.from_wkb(bytes.fromhex(geo[i])))
            )
        }
        for i in good
    }
    save(w / k, shapes)
    if not (W / (k + ".json")).exists():
        return
    urls = read(W / (k + ".json"))
    if not urls or (w / (k + ".dem")).exists():
        return
    save(w / (k + ".json"), urls)
    u.disk_sample()
    with patch.object(prev, "W", w):
        prev.mosaic(k)


def gridjob(k):
    try:
        fetch_grid(k)
    except SOURCE_ERRORS as ex:
        print(k, reason(ex), flush=True)
        save(W / (k + ".failure"), reason(ex))


def dedupe():
    keys = {r["pid"].upper() for p in W.glob("*.safe") for r in read(p)["rows"]}
    refs = {}

    def scan(path, b):
        for k in keys.intersection(
            s.decode().upper() for s in re.findall(rb"[a-zA-Z0-9_.-]{4,}", b)
        ):
            refs.setdefault(k, path)

    for path in [
        n.CLAIMS,
        *[
            a.D / f
            for f in [
                "fs-edge/id.ledger.json.gz",
                "fs-edge/id-counties/ledger.json.gz",
                "owner-blocks/west/id/ledger.json.gz",
            ]
        ],
        *sorted((n.ROOT / "data").glob("snowrecon_us_lidar*.json")),
        *sorted((n.ROOT / "data").glob("snowrecon_us_*/sites.json")),
        *sorted((n.ROOT / "data").glob("snowrecon_us_*/adjacency.json")),
        *sorted((n.ROOT / "data").glob("snowrecon_us_*/layouts.json")),
        *[
            a.D / d
            for d in [
                "id-sweep/index.json",
                "panhandle/index.json",
                "clearwater/index.json",
                "owner-blocks/west/id/layouts.json",
            ]
        ],
        *sorted(a.D.glob("ut-verify/*.json")),
    ]:
        if path.exists():
            scan(
                str(path.relative_to(n.ROOT)),
                gzip.decompress(path.read_bytes())
                if path.suffix == ".gz"
                else path.read_bytes(),
            )
    for path in [
        *a.D.glob("rank*.json"),
        *a.D.glob("id-residual/*.json"),
        *a.D.glob("mtid-gaps/*.json"),
        *a.D.glob("fs-edge/id*.json"),
        *a.D.glob("owner-blocks/west/id/*.json"),
        *n.ROOT.glob("data/snowrecon_us_rank*/handoff.json"),
        *n.ROOT.glob("data/snowrecon_us_*id*.json"),
    ]:
        scan(str(path.relative_to(n.ROOT)), path.read_bytes())
    save(W / "seen", refs)
    print("cited", len(refs), flush=True)


def id_candidates():
    refs = read(W / "seen")
    mask = idmask()
    sh.prepare(mask)
    g, own, mgr = edge.pad("id")
    fee = sh.STRtree(sh.get_parts(g[own != "PVT"]))
    forest = sh.STRtree(sh.get_parts(g[np.isin(mgr, ["USFS", "BLM"])]))
    tribe = edge.layers("id")[2]
    for path in sorted(W.glob("*.safe")):
        c = path.stem
        result = W / (c + ".land")
        if result.exists():
            continue
        rows = read(path)["rows"]
        grouped = defaultdict(list)
        for v in rows:
            grouped[v["pid"]].append(v)
        ledger = {}
        for k, parts in grouped.items():
            v = parts[0]
            d = ledger[k] = {j: v[j] for j in ["block", "kind", "market", "improved"]}
            if k.upper() in refs:
                d.update(status="cited", source=refs[k.upper()])
                continue
            if len(parts) > 1 and len({j["block"] for j in parts}) > 1:
                d.update(status="conflicting keys")
                continue
            p = edge.polygon(
                transform(
                    edge.xy,
                    sh.union_all(
                        [sh.make_valid(sh.geometry.shape(v["geometry"])) for v in parts]
                    ),
                )
            )
            if not p.area or not mask.intersects(p):
                d.update(status="outside mask or no area")
                continue
            inside = p.intersection(mask)
            d["outside_m2"] = p.area - inside.area
            gap = forest.nearest(inside)
            d["contact_m"] = inside.distance(forest.geometries[gap])
            if d["contact_m"] > 5:
                d.update(status="outside 5 m")
                continue
            if len(tribe.query(p, predicate="intersects")):
                d.update(status="tribal")
                continue
            public = edge.clip(fee, p.envelope.buffer(5))
            cut = public.intersection(p)
            if cut.area:
                d["pad"] = u.stats(p, public)
                if d["pad"]["status"] == "boundary_review":
                    d.update(status="boundary review")
                    continue
            d["status"] = "candidate"
            d["geom"] = p.difference(public).wkb_hex
        save(result, ledger)
        print(c, Counter(r["status"] for r in ledger.values()), flush=True)


def measure(k):
    w = W / (k + ".work")
    if not (w / (k + ".dem")).exists():
        return
    meta = read(w / (k + ".dem"))
    save(w / "block.info", meta)
    if not (w / "block.npy").exists():
        (w / "block.npy").symlink_to(w / (k + ".grid1.npy"))
    z = np.load(w / "block.npy", mmap_mode="r")
    t = rio.transform.from_origin(meta["bounds"][0], meta["bounds"][3], 1, 1)
    geo = read(W / (k + ".geo"))
    layouts = read(W / (k + ".plan"))["layouts"]
    polys = {
        j: transform(edge.ll, sh.from_wkb(bytes.fromhex(p)))
        for j, p in geo["lots"].items()
    }
    roads = tiger(sh.union_all(list(polys.values())))
    if roads is None:
        print(k, "roads pending")
        return
    for j, v in sorted(layouts.items(), key=lambda a: len(a[0])):
        dst = w / (j + ".result")
        if dst.exists() or v["status"] != "pending_lidar":
            continue
        g = sh.union_all([polys[i] for i in j.split("+")])
        epsg, p, _inv = nw.a.route.project(n.row(j, g))
        assert epsg == meta["epsg"]
        win = rio.windows.from_bounds(*p.buffer(90).bounds, transform=t)
        y, x = [max(0, 3 * int(a // 3)) for a in (win.row_off, win.col_off)]
        grid = z[
            y : y + 3 * int(win.height // 3 + 2), x : x + 3 * int(win.width // 3 + 2)
        ]
        with patch.object(nw, "snow", lambda _, fit=v["fit"]: fit):
            r = nw.measure(w, j, g, grid, t * rio.Affine.translation(x, y), roads)
        print(k, j, r["status"], r.get("return_m"), flush=True)
        save(dst, r)


def measurements(keys):
    for k in keys:
        try:
            measure(k)
        except SOURCE_ERRORS as ex:
            import traceback

            traceback.print_exc()
            save(W / (k + ".problem"), reason(ex))


def coarse(g, fit, src):
    x, y, X, Y = g.bounds
    z, t = merge(
        src,
        bounds=(x - 0.0004, y - 0.0004, X + 0.0004, Y + 0.0004),
        nodata=np.nan,
        dtype="float32",
    )
    z = z[0].astype(float)
    inside = nw.a.geometry_mask([g], z.shape, t, invert=True)
    missing = int((inside & ~np.isfinite(z)).sum())
    if missing or not inside.any():
        return {
            "status": "pending 10 m coverage",
            "missing": missing,
            "cells": int(inside.sum()),
        }
    dy, dx = np.gradient(
        z, abs(t.e) * 111120, t.a * 111320 * np.cos(np.radians(g.centroid.y))
    )
    slope = np.degrees(np.arctan(np.hypot(dx, dy)))
    m = inside & (z >= fit["floor_m"])
    relief = max(
        0, float(z[inside].max()) - max(fit["floor_m"], float(z[inside].min()))
    )
    labels, num = ndimage.label(m & (slope >= 15) & (slope <= 25), np.ones((3, 3)))
    span = (
        float(
            np.max(
                ndimage.maximum(z, labels, np.arange(1, num + 1))
                - ndimage.minimum(z, labels, np.arange(1, num + 1))
            )
        )
        if num
        else 0.0
    )
    return {
        "status": "triaged"
        if relief >= 150 and span > 0
        else "relief short"
        if relief < 150
        else "no connected return",
        "relief_m": relief,
        "margin_m": relief - 150,
        "span_m": span,
    }


def triage():
    mask = idmask()
    sh.prepare(mask)
    jobs = defaultdict(list)
    tables = {}
    for path in sorted(W.glob("*.land")):
        dest = path.with_suffix(".tri")
        table = tables[dest] = read(dest) if dest.exists() else {}
        for k, d in read(path).items():
            if d["status"] != "candidate" or k in table:
                continue
            p = sh.from_wkb(bytes.fromhex(d["geom"]))
            if not mask.covers(p.centroid) or not p.intersection(mask).area:
                table[k] = {"status": "mask edge"}
                continue
            g = transform(edge.ll, p)
            fit = nw.snow(g)
            if not qualifies(fit):
                table[k] = {"status": "no floor", "fit": fit}
                continue
            crop = transform(edge.ll, p.intersection(mask))
            jobs[tuple(edge.terrain_files(crop.buffer(0.0004)))].append(
                (dest, k, crop, fit)
            )
        save(dest, table)
    print("jobs", sum(map(len, jobs.values())), flush=True)

    def local(tile):
        return CACHE / "dem" / f"USGS_13_{tile}.tif"

    def worker(pair):
        tiles, rows = pair
        from contextlib import ExitStack

        with (
            ThreadingHTTPServer(("127.0.0.1", 0), n.audit.Meter) as server,
            ExitStack() as stack,
        ):
            server.urls = {}
            server.sizes = {}
            server.failure = None
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            src = []
            for dest, k, g, fit in rows:
                if int((W / "bytes").read_text()) > n.LIMIT - 2**26:
                    tables[dest][k] = {"status": "pending 10 m budget", "fit": fit}
                    continue
                try:
                    if not src:
                        for tile in tiles:
                            name = "/" + local(tile).name
                            server.urls[name] = edge.mt.AWS + tile + name
                            src.append(
                                stack.enter_context(
                                    rio.open(
                                        local(tile)
                                        if local(tile).exists()
                                        else f"/vsicurl/http://127.0.0.1:{server.server_port}"
                                        + name
                                    )
                                )
                            )
                    if server.failure or len(src) != len(tiles):
                        raise OSError("tile")
                    v = coarse(g, fit, src)
                except SOURCE_ERRORS as ex:
                    v = {"status": "pending 10 m range", "error": reason(ex)}
                tables[dest][k] = dict(v, fit=fit, tiles=tiles)
            print(
                tiles,
                len(rows),
                str(server.failure),
                (W / "bytes").read_text(),
                flush=True,
            )

    with (
        patch.object(n.audit, "guard", u.disk_sample),
        patch.object(n.audit, "reserve", n.locked_reserve),
        rio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        ),
        ThreadPoolExecutor(5) as pool,
    ):
        for _ in pool.map(worker, sorted(jobs.items(), key=lambda v: -len(v[1]))):
            for dest, t in tables.items():
                save(dest, t.copy())


def ranking():
    found = []
    for path in sorted(W.glob("*.tri")):
        land = read(path.with_suffix(".land"))
        for k, v in read(path).items():
            if v["status"] == "triaged" and land[k]["block"]:
                found.append((v["margin_m"], path.stem, k, land[k]["block"]))
    return sorted(found, reverse=True)


def picks():
    seen = set()
    for margin, c, k, b in ranking():
        if (c, b) in seen:
            continue
        seen.add((c, b))
        yield c, k, b
        if len(seen) == 15:
            break


def neighbours(c, k, b):
    rows = read(W / (c + ".safe"))["rows"]
    seed = sh.union_all(
        [sh.make_valid(sh.geometry.shape(v["geometry"])) for v in rows if v["pid"] == k]
    )
    url = source(c)[0]
    ids = post(
        url,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, seed.buffer(0.0001).bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        returnIdsOnly="true",
    )["objectIds"]
    near = defaultdict(list)
    for v, t in object_rows(c, sorted(ids)):
        if not v["geometry"]:
            continue
        p = sh.make_valid(sh.geometry.shape(v["geometry"]))
        if seed.intersects(p):
            near[v["pid"] or "unkeyed"].append((v, t, p))
    token = {t for _, t, _ in near[k]}
    if len(token) != 1 or not next(iter(token)):
        raise ValueError("identity")
    seen = read(W / "seen")
    table = {}
    for j, parts in near.items():
        p = sh.union_all([r[2] for r in parts])
        same = all(t in token and not v["public"] for v, t, _ in parts)
        value = max([v.get("market") or 0 for v, t, _ in parts]) or None
        d = table[j] = {
            "same": same,
            "block": b if same else None,
            "kind": u.dd.classify(next(iter(token))[0].upper())
            if same
            else "other or unknown",
            "market": value,
            "high_value": value >= 1000000 if value else None,
            "improved": parts[0][0].get("improved"),
            "contact": prev.contact(transform(edge.xy, seed), transform(edge.xy, p)),
        }
        if not same or j == "unkeyed":
            d["reason"] = "unkeyed, public or different record"
        elif j.upper() in seen:
            d.update(reason="cited", source=seen[j.upper()])
        elif j != k and not d["contact"]["connected"]:
            d["reason"] = "disconnected"
        elif not region_mask().covers(transform(edge.xy, p).centroid):
            d["reason"] = "mask edge"
        else:
            d.update(geometry=sh.geometry.mapping(p), reason="check")
    return table


@lru_cache(None)
def region_mask():
    m = idmask()
    sh.prepare(m)
    return m


def boundary(url, field, area):
    box = area.envelope.buffer(0.0004)
    rows = u.clean_request(
        url,
        f="geojson",
        geometry=",".join(map(str, box.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="1=1",
        outSR=4326,
        outFields=field,
    )["features"]
    pieces = []
    for f in rows:
        agency = str(f["properties"][field]).upper()
        if agency in ["PVT", "PRIVATE", "P"] or not f["geometry"]:
            continue
        p = transform(
            edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"])).intersection(box)
        )
        pieces.append((p, agency))
    return sh.union_all([p for p, j in pieces]), sh.union_all(
        [
            p
            for p, j in pieces
            if j
            in ["BLM", "USFS", "FS", "U.S. FOREST SERVICE", "BUREAU OF LAND MANAGEMENT"]
        ]
    )


def idplan(job):
    c, k, b = job
    key = "UTID" + c + str(b)
    dest = W / (key + ".plan")
    if dest.exists():
        return
    cache = W / (key + ".adj")
    out = {"county": c, "root": k, "block": b, "layouts": {}}
    try:
        if not cache.exists():
            save(cache, neighbours(c, k, b))
        table = read(cache)
        geo = {
            j: sh.geometry.shape(v.pop("geometry"))
            for j, v in table.items()
            if "geometry" in v
        }
        out["contacts"] = table
        area = sh.union_all(list(geo.values()))
        op = operating(geo)
        env = transform(edge.xy, area).envelope.buffer(50)
        public = {"pad": edge.clip(FEE, env)}
        forests = {"pad": edge.clip(FOREST, env)}
        for name, url, field in [
            ("idl", u.IDL, "MGMT_AGNCY"),
            ("sma", u.dd.top.SMA, "ADMIN_AGENCY_CODE"),
        ]:
            out["host"] = url
            public[name], forests[name] = boundary(url, field, area)
        del out["host"]
        lots = {}
        for j, g in geo.items():
            p = transform(edge.xy, g)
            v = table[j]
            v.update(
                operating=op[j],
                cuts={i: u.stats(p, q) for i, q in public.items()},
                forest_m={
                    i: p.distance(q) if not q.is_empty else None
                    for i, q in forests.items()
                },
            )
            if op[j]["trigger"]:
                v["reason"] = "not a lead: resort or club land"
            elif len(TRIBE.query(p, predicate="intersects")):
                v["reason"] = "tribal"
            elif any(r["status"] == "boundary_review" for r in v["cuts"].values()):
                v["reason"] = "boundary review"
            elif j == k and not all(
                d is not None and d <= 5 for d in v["forest_m"].values()
            ):
                v["reason"] = "forest edge not confirmed on every layer"
            else:
                v["reason"] = "eligible for measurement"
                lots[j] = edge.polygon(
                    p.difference(sh.union_all(list(public.values())))
                )
        if k in lots:
            combos = ut.b.connected(lots, table, [k])
            for j, d in combos.items():
                g = sh.union_all([geo[i] for i in j.split("+")])
                d["fit"] = nw.snow(g)
                d["status"] = (
                    "disconnected"
                    if not d["connected"]
                    else "no_floor"
                    if not qualifies(d["fit"])
                    else "reserve"
                    if len(j.split("+")) > 3
                    else "pending_lidar"
                )
            out["layouts"] = combos
            save(
                W / (key + ".geo"),
                {
                    "lots": {j: g.wkb_hex for j, g in lots.items()},
                    "nf": forests["pad"].wkb_hex,
                },
            )
            catalog(key, area)
        out["reason"] = table[k]["reason"]
    except SOURCE_ERRORS as ex:
        import traceback

        traceback.print_exc()
        out.update(reason="pending_retry", error=reason(ex))
        out.setdefault("host", source(c)[0])
    save(dest, out)
    print(key, k, out["reason"], len(out["layouts"]), flush=True)


def idplans():
    global FEE, FOREST, TRIBE
    g, own, mgr = edge.pad("id")
    FEE = sh.STRtree(sh.get_parts(g[own != "PVT"]))
    FOREST = sh.STRtree(sh.get_parts(g[np.isin(mgr, ["USFS", "BLM"])]))
    TRIBE = edge.layers("id")[2]
    region_mask()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(idplan, list(picks())))


def cache_screen():
    ids = sorted(read(W / "Cache.blocks")["lots"])
    url = u.dd.SOURCES["Cache"]

    def query(where):
        d = u.get(
            url,
            f="json",
            where=where,
            outFields="tax_id,owner_name,owner_address1,owner_address2,owner_city_state_zip,zone_primary,zone_secondary,building_sqr_feet,land_market_value,building_market_value,restricted,conservation_easement_entry",
            returnGeometry="false",
        ).json()
        assert "features" in d and not d.get("exceededTransferLimit")
        return [f["attributes"] for f in d["features"]]

    def pair(v):
        loc = (v["owner_city_state_zip"] or "").rsplit(None, 1)
        unit = (
            ut.tuple_key(
                " ".join(filter(None, [v["owner_address1"], v["owner_address2"]])), *loc
            )
            if len(loc) == 2
            else None
        )
        return n.ob.normalize(v["owner_name"]), unit

    terms = web.TERMS + (
        "Beaver Mountain",
        "Cherry Peak",
        "Ski Club",
        "Ski Resort",
        "Ski Area",
    )
    controls = query(
        " OR ".join("UPPER(owner_name) LIKE '%" + t.upper() + "%'" for t in terms)
    )
    records = query(
        "tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")"
    )
    refs = list(map(pair, controls))
    import csv
    import io

    data = list(csv.DictReader(io.StringIO(u.get(ut.IRS).content.decode("latin1"))))
    irs = [
        (
            n.ob.normalize(v["NAME"]),
            ut.tuple_key(v["STREET"], v["CITY"] + " " + v["STATE"], v["ZIP"]),
        )
        for v in data
    ]
    clubs = [
        a
        for a, r in zip(irs, data)
        if r["SUBSECTION"].zfill(2) == "07"
        or r["NTEE_CD"].startswith("N68")
        or re.search(r"\b(SKI|SKIING|RESORT|SNOWBOARD)\b", r["NAME"].upper())
    ]
    result = {}
    for v in records:
        k = next(
            i for i in ids if i.replace("-", "") == v["tax_id"].strip().replace("-", "")
        )
        assert k not in result
        value = (v["land_market_value"] or 0) + (v["building_market_value"] or 0)
        result[k] = {
            "zones": [v["zone_primary"], v["zone_secondary"]],
            "assessor_built": bool(
                v["building_sqr_feet"] or v["building_market_value"]
            ),
            "county_market": value,
            "county_high": value >= 1000000,
            "restriction_flag": bool(v["restricted"]),
            "easement_flag": bool(v["conservation_easement_entry"]),
            "unit_available": bool(pair(v)[1]),
            "county": ut.comparison(pair(v), refs),
            "eo": ut.comparison(pair(v), irs),
            "club": ut.comparison(pair(v), clubs),
        }
    save(W / "cache-screen", {"control_count": len(refs), "lots": result})
    print(len(result), len(refs), flush=True)


def parts():
    for path in sorted(W.glob("UTID*.plan")):
        if "_" in path.stem:
            continue
        d = read(path)
        j = d["root"]
        if d["layouts"].get(j, {}).get("status") != "disconnected":
            continue
        geo = read(path.with_suffix(".geo"))
        pieces = sorted(
            sh.get_parts(sh.from_wkb(bytes.fromhex(geo["lots"][j]))),
            key=lambda p: -p.area,
        )
        d["areas_m2"] = [p.area for p in pieces]
        d["coincident"] = [
            k
            for k, v in d["contacts"].items()
            if k != j and v["contact"]["overlap_m2"] >= sum(d["areas_m2"]) * 0.999
        ]
        if d["coincident"]:
            d["reason"] = "disconnected and overlapping parcel records"
        else:
            d["reason"] = "disconnected • components only"
            for idx, p in enumerate(pieces):
                k = path.stem + "_" + str(idx)
                fit = nw.snow(transform(edge.ll, p))
                save(
                    W / (k + ".plan"),
                    {
                        "layouts": {
                            j: {
                                "fit": fit,
                                "connected": True,
                                "block": d["block"],
                                "status": "pending_lidar"
                                if qualifies(fit)
                                else "no_floor",
                            }
                        }
                    },
                )
                save(W / (k + ".geo"), {"lots": {j: p.wkb_hex}, "nf": geo["nf"]})
                save(W / (k + ".json"), read(path.with_suffix(".json")))
        save(path, d)


def distances():
    groups = []
    for path in sorted(W.glob("UT*.plan")):
        d = read(path)
        if "root" in d:
            j = d["root"]
            g = sh.union_all(
                [
                    sh.make_valid(sh.geometry.shape(r["geometry"]))
                    for r in read(W / (d["county"] + ".safe"))["rows"]
                    if r["pid"] == j
                ]
            )
            groups.append([path.stem, None, None, sh.geometry.mapping(g)])
        if not d["layouts"]:
            continue
        geo = read(path.with_suffix(".geo"))["lots"]
        for key in d["layouts"]:
            p = sh.union_all(
                [sh.from_wkb(bytes.fromhex(geo[j])) for j in key.split("+")]
            )
            groups.append(
                [
                    path.stem + "/" + key,
                    None,
                    None,
                    sh.geometry.mapping(transform(edge.ll, p)),
                ]
            )
    result = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", groups)]
    )
    save(W / "distances", {k: n.travel(result, k) for k, *_ in groups})


def high_corner(w, j, geo):
    name = w.stem
    meta = read(w / (name + ".dem"))
    t = rio.transform.from_origin(meta["bounds"][0], meta["bounds"][3], 1, 1)
    z = np.load(w / (name + ".grid1.npy"), mmap_mode="r")
    f = a.project(5070, meta["epsg"])
    p = transform(
        f,
        sh.union_all(
            [sh.from_wkb(bytes.fromhex(geo["lots"][i])) for i in j.split("+")]
        ),
    )
    nf = transform(f, sh.from_wkb(bytes.fromhex(geo["nf"])))
    line = p.intersection(nf.buffer(5))
    if not line.area:
        return {"area_m2": 0}
    mask = nw.a.geometry_mask([line], z.shape, t, invert=True) & np.isfinite(z)
    if not mask.any():
        return {"area_m2": line.area, "cells": 0}
    y, x = np.unravel_index(np.where(mask, z, -np.inf).argmax(), z.shape)
    point = sh.Point(t * (x + 0.5, y + 0.5))
    return {
        "area_m2": line.area,
        "cells": int(mask.sum()),
        "high_m": float(z[y, x]),
        "gap_m": point.distance(nf),
        "xy": list(point.coords[0]),
        "epsg": meta["epsg"],
    }


EXCLUDED = "not a lead: resort or club land"
PRIOR = "data/snowrecon_us_blocks_ut_nv_id/layouts.json"


def outcome(v, contacts, lots):
    if any(
        contacts[j].get("blocked") or contacts[j].get("operating", {}).get("trigger")
        for j in lots
    ):
        return EXCLUDED
    if v.get("missing") != 0 or v["status"] != "measured":
        return "pending_lidar"
    if v["assessment"] == "fail":
        return "terrain short"
    if len(lots) > 1 and not v.get("block"):
        return "comparison only"
    return "terrain met • affiliation review"


def details(k, d, travel, old):
    table = d.get("contacts", {})
    for j, v in table.items():
        if "contact" in v:
            adjacency = v.pop("contact")
            if j != d.get("root"):
                v["adjacency"] = adjacency
        if v.get("reason") == "check":
            v["reason"] = "pending boundary checks"
    w = W / (k + ".work")
    if (w / (k + ".dem")).exists():
        d["dem"] = read(w / (k + ".dem"))
        geo = read(W / (k + ".geo"))
    for j, v in d["layouts"].items():
        v["travel_km"] = travel[k + "/" + j]
        if j in old:
            v["citation"] = PRIOR + "#" + j
        dst = w / (j + ".result")
        if not dst.exists():
            if v["status"] == "pending_lidar":
                v["reason"] = next(
                    (
                        read(W / (k + s))
                        for s in [".problem", ".failure", ".err"]
                        if (W / (k + s)).exists()
                    ),
                    "no complete native window",
                )
            continue
        r = read(dst)
        assert r["fit"] == v["fit"]
        v.update(r)
        v["status"] = outcome(v, table, j.split("+"))
        v.pop("assessment", None)
        if "routes" in v:
            out = OUT / "routes"
            out.mkdir(exist_ok=True)
            path = out / (k + "-" + j + ".json")
            save(path, v.pop("routes"))
            v["lines"] = str(path.relative_to(OUT))
            v["clear"] = {i: t["clear"] for i, t in read(path).items()}
            if k.startswith("UTID"):
                v["high_corner"] = high_corner(w, j, geo)
    return d


def publish():
    old = read(n.ROOT / PRIOR)
    travel = read(W / "distances")
    west = {
        i["id"]: i for i in read(n.ROOT / "data/snowrecon_us_lidar_west.json")["rows"]
    }
    cache = read(W / "cache-screen")
    utah = ut_rows()
    for r in utah:
        if not r["qualifies"]:
            r["status"] = "R0 below threshold"
            continue
        k = "UT" + str(r["rank"])
        plan = read(W / (k + ".plan"))
        if r["rank"] == 669:
            plan["extension_ring"] = read(W / "ring")
        if r["county"] == "Cache":
            for j, v in plan["contacts"].items():
                if j in cache["lots"]:
                    info = v["county_screen"] = cache["lots"][j]
                    v["blocked"] = (
                        v.get("blocked", False)
                        or any(info["club"].values())
                        or any(info["county"].values())
                    )
        r.update(details(k, plan, travel, old))
        if r["id"] in west:
            prior = west[r["id"]]
            r["prior"] = {
                "source": "data/snowrecon_us_lidar_west.json#" + r["id"],
                "floor_m": prior["floor_m"],
                "return_m": prior["metrics"]["return_m"],
            }
        j = n.key(r["lots"])
        r["status"] = r["layouts"].get(j, {}).get("status", "boundary review")
        r["parent"] = j
        if j in r["layouts"]:
            assert r["layouts"][j]["fit"]["floor_m"] == r["floor_m"]
        r["holds"] = [
            i for i, v in r["layouts"].items() if v["status"].startswith("terrain met")
        ]
        r["comparison_only"] = len(r["lots"]) > 1 and not r["layouts"].get(j, {}).get(
            "block"
        )
    idaho = []
    for c, j, b in picks():
        k = "UTID" + c + str(b)
        r = read(W / (k + ".plan"))
        r["travel_km"] = travel[k]
        if r["reason"] == "eligible for measurement":
            r["reason"] = "public boundary checks complete"
        r["triage"] = read(W / (c + ".tri"))[j]
        details(k, r, travel, old)
        r["components"] = []
        for p in sorted(W.glob(k + "_*.plan")):
            part = read(p)
            part["contacts"] = {j: r["contacts"][j]}
            r["components"].append(details(p.stem, part, travel, old))
        r["status"] = r["layouts"].get(j, {}).get("status", r["reason"])
        idaho.append(r)
    county = {}
    ledger = {}
    for path in sorted(W.glob("*.land")):
        c = path.stem
        inv = read(path.with_suffix(".ids"))
        safe = read(path.with_suffix(".safe"))
        tri = read(path.with_suffix(".tri"))
        land = read(path)
        for j, d in land.items():
            d.pop("geom", None)
            if "outside_m2" in d:
                d["outside_m2"] = max(0, d["outside_m2"])
            if d.get("market") is not None:
                d["high_value"] = d["market"] >= 1000000
            if "contact_m" in d:
                d["edge_m"] = d.pop("contact_m")
            if d["status"] == "candidate":
                v = d["triage"] = tri[j]
                if v["status"] == "triaged":
                    v["selection"] = (
                        "selected block"
                        if (c, j, d["block"]) in picks()
                        else "no comparable key"
                        if not d["block"]
                        else "lower margin or same block"
                    )
        ledger[c] = land
        county[c] = {
            "url": inv["url"],
            "edge_m": inv["edge_m"],
            "returned": len(inv["ids"]),
            "failures": inv["failures"],
            "omissions": safe["counts"],
            "private_rows": len(safe["rows"]),
            "counts": Counter(v["status"] for v in land.values()),
            "triage": Counter(v["status"] for v in tri.values()),
            "coverage": "pending_retry"
            if inv["failures"] or "pending_retry" in safe["counts"]
            else "no usable private rows • coverage uncertain"
            if not land
            else "returned records only",
        }
    save(OUT / "triage.json", ledger)
    free = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    maskdata = read(OUT / "nodes.json")
    report = {
        "utah": utah,
        "idaho": sorted(idaho, key=lambda r: r["status"] == EXCLUDED),
        "counties": county,
        "nodes": len(maskdata["nodes"]),
        "qualified": maskdata["qualified"],
        "sources": {
            "cache": u.dd.SOURCES["Cache"],
            "controls": cache["control_count"],
            "irs": {s: read(W / (s + ".irs")) for s in ["ut", "id"]},
            "osm": read(W / "pins"),
            "idl": u.IDL,
            "sma": u.dd.top.SMA,
            "ut": uf.UT,
            "tnm": n.audit.route.TNM,
            "coarse": edge.mt.AWS,
        },
        "meter": {
            "bytes": int((W / "bytes").read_text()),
            "minimum_free": min(free),
            "samples": len(free),
            "last_free": free[-1],
        },
    }
    save(OUT / "disk.json", {"unit": "bytes free", "df_samples": free})
    save(OUT / "index.json", report)
    print(
        report["meter"],
        Counter(
            v["status"] for r in utah + idaho for v in r.get("layouts", {}).values()
        ),
    )


def cache_ring():
    d = read(W / "UT669.plan")
    ids = {
        j
        for k, v in d["layouts"].items()
        if (W / "UT669.work" / (k + ".result")).exists()
        and read(W / "UT669.work" / (k + ".result"))["assessment"] != "fail"
        for j in k.split("+")
    }
    roots = {
        j: sh.geometry.shape(r["geometry"])
        for j, r in read(W / "669").items()
        if j in ids
    }
    if not roots:
        save(W / "ring", {})
        return
    g = sh.union_all(list(roots.values()))
    data = u.clean_request(
        n.w.URLS["UT-Cache"],
        f="geojson",
        outFields="PARCEL_ID,OWN_TYPE",
        outSR=4326,
        geometryPrecision=9,
        where="1=1",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, g.buffer(0.0001).bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    hits = defaultdict(list)
    for f in data["features"]:
        if f.get("geometry"):
            p = sh.make_valid(sh.geometry.shape(f["geometry"]))
            if p.intersects(g):
                hits[f["properties"]["PARCEL_ID"] or "unkeyed"].append(p)
    assert ids <= hits.keys()
    with patch.object(
        u.dd, "public", lambda url, **params: u.get(url, **params).content
    ):
        names = u.dd.identities("Cache", sorted(hits.keys() - {"unkeyed"}))
    labels = u.blocks(sorted(hits), names)
    for k, parts in sorted(hits.items()):
        p = sh.union_all(parts)
        labels[k]["adjoins"] = {
            i: prev.contact(transform(edge.xy, p), transform(edge.xy, q))
            for i, q in roots.items()
            if k != i and p.intersects(q)
        }
        labels[k]["basis"] = (
            "original ring"
            if k in d["contacts"]
            else "second ring • outside parent search"
        )
    save(W / "ring", labels)


def run():
    if not os.environ.get("SNOW_NEIGHBOUR_WORK"):
        raise ValueError("Set SNOW_NEIGHBOUR_WORK to an empty scratch directory")
    W.mkdir(exist_ok=True)
    if any(W.iterdir()):
        raise ValueError("Use clean scratch")
    init()
    save(W / "rows", list(rows()))
    utgeo()
    checks()
    identities()
    footprints()
    utop()
    u.disk_sample()
    prev.pad()
    audit_all()
    planut()
    cache_screen()
    catalog_ut()
    for state in ["UT", "ID"]:
        if state == "ID":
            epa()
            mask()
            if not idmask().is_empty:
                paths()
                inventory_all()
                acquire_all()
                dedupe()
                id_candidates()
                triage()
                idplans()
                parts()
        keys = sorted(
            p.stem
            for p in W.glob("UT*.plan")
            if p.stem.startswith("UTID") == (state == "ID") and read(p)["layouts"]
        )
        with ProcessPoolExecutor(4) as pool:
            list(pool.map(gridjob, keys))
        measurements(keys)
        if state == "UT":
            cache_ring()
    distances()
    u.disk_sample()
    publish()


if __name__ == "__main__":
    run()
