"""Index-only recheck. Product envelopes are upper bounds, never valid pixel evidence."""

import datetime
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import rasterio as rio
import requests
import shapely as sh
import snowrecon_ak_snowfit as ak
import snowrecon_lidar_ept_path as e
import snowrecon_us_gates as us
from pyproj import Transformer
from rasterio.features import geometry_mask
from shapely.ops import transform
from snowrecon_ak_owner_blocks import DGGS
from snowrecon_nv_mt_lidar_floor import MSLT

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/snowrecon_us"
OUT = D / "lidar69"
IDS = [
    "PNW-53041-034760000000",
    "PNW-53041-034792000000",
    "PNW-53041-034866001000",
    "FSE-289-WA-A5A35121B8C52BC3",
    "FSE-309-WA-180C68A6D254C193",
    "OBW-WA-50790BC445CDA389",
    "PNW-53053-0718291000",
    "PNA-27B363826C252930",
    "SC-53039-04101400000100-04101400000200",
    "FSE-28-MT-BC5A753D7453A623",
    "ASM-MT-A649EAA143C999F5",
    "FSE-30-MT-4BCEA1EF20D7C57B",
    "AKB-KENAI-19102027-19102038-19113021-19113040-19113056",
]
FILES = [
    "pnw-sweep/index",
    "pnw-assemblies/index",
    "south-cascades/index",
    "mt-assemblies-3/index",
    "fs-edge/mt",
    "fs-edge/wa-south",
    "fs-edge/wa-north",
    "alaska/blocks-kenai",
]


def rows():
    result = {}
    for f in FILES:
        for r in json.loads((D / (f + ".json")).read_text())["rows"]:
            key = r["snowrecon_id"]
            if key == "PNW-53053-0718201000":
                key = IDS[5]
            if key in IDS:
                result[key] = r
    assert set(result) == set(IDS)
    return result


def project(a, b):
    return Transformer.from_crs(a, b, always_xy=True).transform


def footprint(r):
    g = sh.geometry.shape(r["geometry"])
    crs = 32601 + int((g.centroid.x + 180) // 6)
    f = project(4326, crs)
    lines = [
        sh.LineString(r[k])
        for k in ["cat", "cat_line", "descent"]
        if isinstance(r.get(k), list) and len(r[k]) > 1
    ]
    p = transform(f, g).buffer(5)
    if lines:
        p = p.union(transform(f, sh.union_all(lines)).envelope.buffer(5))
    return p, crs, transform(project(crs, 4326), p.envelope).bounds


def get(key, url, params=None, post=False):
    if url not in {
        e.TNM,
        e.PORTALS["wa"],
        e.PORTALS["aws"],
        e.PORTALS["index"],
        DGGS,
        e.MT + "/query",
        MSLT + "/query",
        "https://elevation.alaska.gov/project.json",
        "https://elevation.alaska.gov/query.json",
        DGGS + "homer_2019_dtm/ImageServer",
        DGGS + "homer_2019_hydro_dtm/ImageServer",
    }:
        raise ValueError("Only index endpoints are allowed")
    path = W / key
    if path.exists():
        return json.loads(path.read_text())
    free = (
        int(
            subprocess.check_output(["df", "-k", "."], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )
    used = sum(json.loads(l)["bytes"] for l in (W / "meter").read_text().splitlines())
    cap = min(128 * 2**20, (2**31 - used) // 3, (free - 5 * 2**30) // 3)
    if cap <= 65536:
        raise RuntimeError("disk or transfer limit")
    b = bytearray()
    try:
        with requests.request(
            "POST" if post else "GET",
            url,
            **({"data": params} if post else {"params": params}),
            stream=True,
            timeout=40,
        ) as resp:
            resp.raise_for_status()
            for chunk in resp.iter_content(65536):
                b.extend(chunk)
                if len(b) >= cap - 65536:
                    raise RuntimeError("meter")
            data = json.loads(b)
    except (requests.RequestException, ValueError) as exc:
        data = {
            "error": str(exc.response.status_code)
            if getattr(exc, "response", None) is not None
            else type(exc).__name__
        }
    with (W / "meter").open("a") as o:
        print(json.dumps({"key": key, "bytes": len(b), "free": free}), file=o)
    path.write_text(json.dumps(data, separators=(",", ":")))
    print(
        key,
        len(b),
        str(
            len(data)
            if isinstance(data, list)
            else data.get("error", data.get("total", list(data)[:3]))
        )[:120],
        flush=True,
    )
    return data


def collect():
    with (W / "date").open("x") as stamp:
        stamp.write(datetime.date.today().isoformat())
    (W / "meter").touch()
    get("wa", e.PORTALS["wa"])
    get("aws", e.PORTALS["aws"])
    get("ak", DGGS, {"f": "json"})
    for i, key in enumerate(IDS):
        box = ",".join(map(str, footprint(source[key])[2]))
        for kind, ds in [
            ("dem", "Digital Elevation Model (DEM) 1 meter"),
            ("lpc", "Lidar Point Cloud (LPC)"),
        ]:
            offset = 0
            while True:
                d = get(
                    f"{i}-{kind}-{offset}",
                    e.TNM,
                    {
                        "datasets": ds,
                        "bbox": box,
                        "max": 100,
                        "offset": offset,
                        "outputFormat": "JSON",
                    },
                )
                offset += len(d.get("items", []))
                if not d.get("items") or offset >= d["total"]:
                    break
        if 9 <= i <= 11:
            for k, url, fields in [
                ("mt", e.MT, "ProjectName,CollectionStatus,ProjectDownload"),
                ("tile", MSLT, "Tile_ID,ProjName,AcquisitionDate"),
            ]:
                get(
                    f"{i}-{k}",
                    url + "/query",
                    {
                        "f": "json",
                        "geometry": box,
                        "geometryType": "esriGeometryEnvelope",
                        "inSR": 4326,
                        "spatialRel": "esriSpatialRelIntersects",
                        "returnGeometry": "true",
                        "outSR": 4326,
                        "outFields": fields,
                    },
                )


def supplementary():
    if get("aws", e.PORTALS["aws"]).get("error") == "404":
        get("ept", e.PORTALS["index"])
    for name in ["homer_2019_dtm", "homer_2019_hydro_dtm"]:
        get(name, DGGS + name + "/ImageServer", {"f": "json"})
    get("projects", "https://elevation.alaska.gov/project.json")
    get(
        "hits",
        "https://elevation.alaska.gov/query.json",
        {
            "geojson": json.dumps(
                sh.geometry.mapping(sh.box(*footprint(source[IDS[-1]])[2]))
            )
        },
        True,
    )


def retry(i, kind):
    box = ",".join(map(str, footprint(source[IDS[i]])[2]))
    ds = {
        "dem": "Digital Elevation Model (DEM) 1 meter",
        "lpc": "Lidar Point Cloud (LPC)",
    }[kind]
    return get(
        f"{i}-{kind}-retry",
        e.TNM,
        {"datasets": ds, "bbox": box, "max": 500, "outputFormat": "JSON"},
    )


def read(path):
    return json.loads(path.read_text())


def fit(row, alaska=False):
    c = sh.geometry.shape(row["geometry"]).centroid
    if alaska:
        d = ROOT / "data"
        loc = {r["id"]: r for r in read(d / "snowrecon_us_ak_snowfit.json")["stations"]}
        stations = [
            {**loc[r["id"]], **r}
            for r in read(d / "snowrecon_us_ak_snowfit_2.json")["stations"]
            if r["eligible"]
        ]
        f = ak.local(stations, c.y, c.x)
    else:
        with patch.object(
            us.sl, "fetch", lambda key, url: (us.sl.CACHE / key).read_text()
        ):
            f = us.floor(c.y, c.x)
    ok = f["n"] >= 6 and f["r2"] is not None and f["r2"] >= 0.4
    return {
        "centroid": [c.x, c.y],
        "n": f["n"],
        "r2": f["r2"],
        "floor_m": f["floor_m"] if ok else None,
    }


def backup():
    replay = read(W / "replay")
    folders = ["utah/index", "plateaus/index", "rich/plots", "fs-edge/ut"]
    byid = {
        r["snowrecon_id"]: r for f in folders for r in read(D / (f + ".json"))["rows"]
    }
    results = []
    for r in replay["sites"]:
        if "UT" in r["id"].split("-"):
            results.append(dict(rank=r["rank"], id=r["id"], **fit(byid[r["id"]])))
    assert len(results) > 0 and min(r["rank"] for r in results) > 560
    return {
        "sha": replay["sha"],
        "last_rank": replay["sites"][-1]["rank"],
        "sites": results,
    }


def coverage_gate(covered, required):
    return 0 < required and 0 <= covered <= required and 100 * covered >= 99 * required


def mask_counter(poly, crs):
    x, y, X, Y = poly.bounds
    t = rio.transform.from_origin(math.floor(x), math.ceil(Y), 1, 1)
    shape = (math.ceil(Y) - math.floor(y), math.ceil(X) - math.floor(x))

    def mask(p):
        return geometry_mask([p], shape, t, invert=True)

    need = mask(poly)
    total = int(need.sum())

    def count(geos):
        if not geos:
            return 0
        hit = sh.union_all([transform(project(4326, crs), g) for g in geos])
        return int((need & mask(hit)).sum())

    return total, count


def tnm(i, kind):
    key = f"{i}-{kind}"
    items = []
    while True:
        d = read(W / f"{key}-{len(items)}")
        if d.get("error") and not items and (W / f"{key}-retry").exists():
            d = read(W / f"{key}-retry")
        if "total" not in d or d.get("errors"):
            return None
        items += d["items"]
        if len(items) == d["total"]:
            route_data = route_response(i, kind)
            if route_data and "total" in route_data:
                assert route_data["total"] == len(route_data["items"])
                items = list(
                    {j["sourceId"]: j for j in items + route_data["items"]}.values()
                )
            return items
        assert d["items"] and len(items) < d["total"]


def bounds(item):
    b = item["boundingBox"]
    return sh.box(b["minX"], b["minY"], b["maxX"], b["maxY"])


def tnm_groups(i, kind, count, total):
    items = tnm(i, kind)
    if items is None:
        return {"not_checked": e.TNM}
    groups = defaultdict(list)
    for item in items:
        groups[item["downloadURL"].split("/")[-3]].append(item)
    result = []
    for name, products in groups.items():
        hits = count([bounds(j) for j in products])
        result.append(
            {
                "project": name,
                "coverage_cells": hits,
                "coverage_pct": 100 * hits / total,
                "at_least_99": coverage_gate(hits, total),
                "dates": sorted({j["publicationDate"] for j in products}),
                "products": [
                    {
                        "tile": j["downloadURL"].split("/")[-1],
                        "published": j["publicationDate"],
                        "updated": j["lastUpdated"][:10],
                        "bbox": bounds(j).bounds,
                    }
                    for j in products
                ],
            }
        )
    return result


def evidence(name):
    return read(ROOT / "data" / ("snowrecon_us_" + name + ".json"))


def route(i):
    key = IDS[i]
    if i in [0, 1, 2, 7, 8]:
        name = {0: "wa_ranks", 1: "wa_ranks", 2: "inland", 7: "inland", 8: "rank64"}[i]
        return evidence(name + "/sites")[key]["grid"]["bounds"]
    if i in [3, 4, 5]:
        return evidence("wa_lpc/results")["rows"][key]["route_box_32610"]
    if i == 6:
        return evidence("rank21_30/27.windows")["bounds"]
    if i == 9:
        return evidence("nv_mt_lidar/sources")["grids"]["28"]["bounds"]
    if i == 10:
        return evidence("rank_mt61/deerlodge")["grid"]["bounds"]
    if i == 11:
        # 1f62fed6, data/snowrecon_us_rank_mt65/324.json, grid.bounds
        return [344427, 5119059, 347817, 5122512]
    return None


def query_bounds(i):
    p, c, b = footprint(source[IDS[i]])
    return (
        transform(project(c, 4326), p.union(sh.box(*route(i))).envelope).bounds
        if route(i)
        else b
    )


def route_index(i):
    box = ",".join(map(str, query_bounds(i)))
    for kind, ds in [
        ("dem", "Digital Elevation Model (DEM) 1 meter"),
        ("lpc", "Lidar Point Cloud (LPC)"),
    ]:
        get(
            f"route-{i}-{kind}",
            e.TNM,
            {"datasets": ds, "bbox": box, "max": 500, "outputFormat": "JSON"},
        )
    if i >= 9:
        for k, url, fields in [
            ("mt", e.MT, "ProjectName,CollectionStatus,ProjectDownload"),
            ("tile", MSLT, "Tile_ID,ProjName,AcquisitionDate"),
        ]:
            get(
                f"route-{i}-{k}",
                url + "/query",
                {
                    "f": "json",
                    "geometry": box,
                    "geometryType": "esriGeometryEnvelope",
                    "inSR": 4326,
                    "spatialRel": "esriSpatialRelIntersects",
                    "returnGeometry": "true",
                    "outSR": 4326,
                    "outFields": fields,
                },
            )


def route_indexes():
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(route_index, range(12)))


# Required-cell counts below have their original grids and precision. They
# must never be combined with envelope counts on the current published shapes.
PRIOR = [
    ("wa_ranks", 2551494, 2551494, "Lewis 31"),
    ("wa_ranks", 1968620, 916359, "Lewis 33"),
    ("inland", 2695171, 1461103, "Lewis 53"),
    ("or3_wa", 447943, 274841, "Lewis FSE-289"),
    ("or3_wa", 1118612, 1118612, "Pierce FSE-309"),
    ("or3_wa", 291315, 291315, "Pierce 0718201000"),
    ("rank21_30", 2658447, 2658447, "Pierce 27"),
    ("inland", 5140754, 5140754, "Lewis 66"),
    ("rank64", 2131604, 2131604, "Klickitat 306"),
    ("nv_mt_lidar", 335990, 14, "Jefferson FSE-28"),
    ("rank_mt61", 40250618, 40250618, "Deer Lodge 135"),
    ("rank_mt61", 1839764, 1839764, "Deer Lodge 324"),
    ("ak64", None, None, "Kenai"),
]
CLOSED = "2026-12-31"
NOTES = [
    "Central Wildfire and Western South were already tested. The older Lewis survey cannot supply same-project points.",
    "Western South points cover only part of the layout. Both DEM projects were tested.",
    "The Western South cloud leaves a gap. Both DEM projects were tested.",
    "The Central Wildfire control missed return by 12.07958984375 m. Lewis 2003 is a different survey.",
    "King north has incomplete point coverage. Pierce 2010 is a different survey.",
    "Pierce A20 EPT misses this lot. The control covered 53928 of 57600 cells. Older clouds are different surveys.",
    "No native 1 m DEM. The Pierce A20 control covered 53928 of 57600 cells and the EPT bounds miss the lot.",
    "The three DEM projects were tested. No usable point-cloud fill.",
    "Western Oregon D23 is a different survey from FEMA HQ D18. No same-project fill.",
    "The Jefferson DEM still has 14 gaps. DNRC ground controls exceeded 0.5 m on 18 of 5860 pairs and 9 of 5294 aligned pairs.",
    "Seven-lot comparison only. Prior cell count covers the search block. Deer Lodge and Powell failed independent controls. Phase 6 is a different survey.",
    "The single has no usable native cells. State controls failed. Phase 6 is a different survey.",
    "DGGS returned Arctic DEM and IfSAR only. Three stations fall short of six. The five lots span three blocks.",
]


def travel(key, access):
    v = access["plots"][key]
    return dict(
        zip(
            ["strip", "public", "airline", "major", "town", "50k", "100k"],
            [v[j * 2 + 1] / 10 for j in [0, 1, 3, 5, 6, 9, 10]],
        )
    )


def msl(i, count, total):
    projects = []
    mt = route_response(i, "mt")
    tiles = route_response(i, "tile")
    if "features" not in mt or "features" not in tiles:
        return {"not_checked": e.MT}
    assert not mt.get("exceededTransferLimit") and not tiles.get(
        "exceededTransferLimit"
    )
    for p in mt["features"]:
        a = p["attributes"]
        name = a["ProjectName"]
        dates = {
            t["attributes"]["AcquisitionDate"]
            for t in tiles["features"]
            if t["attributes"]["ProjName"] == name
        }
        geom = sh.Polygon()
        for ring in p["geometry"]["rings"]:
            geom = geom.symmetric_difference(sh.make_valid(sh.Polygon(ring)))
        cells = count([geom])
        projects.append(
            {
                "project": name,
                "status": a["CollectionStatus"],
                "available": bool(a["ProjectDownload"]),
                "published": None,
                "acquired": sorted(
                    datetime.datetime.fromtimestamp(t / 1000, datetime.timezone.utc)  # noqa: UP017
                    .date()
                    .isoformat()
                    for t in dates
                    if t
                ),
                "cells": cells,
                "coverage_pct": 100 * cells / total,
            }
        )
    return projects


def route_response(i, kind):
    if i == 12:
        return None
    key = f"route-{i}-{kind}"
    path = W / key
    if (W / (key + "-retry")).exists():
        path = W / (key + "-retry")
    data = read(path)
    if data.get("error") == "504" and (W / f"half-{i}-{kind}-1").exists():
        parts = [read(W / f"half-{i}-{kind}-{j}") for j in range(2)]
        if all(
            "items" in part and len(part["items"]) == part["total"] for part in parts
        ):
            items = [item for part in parts for item in part["items"]]
            return {"items": items, "total": len(items)}
    return data


def retry_routes():
    for i in range(12):
        for kind, ds in [
            ("dem", "Digital Elevation Model (DEM) 1 meter"),
            ("lpc", "Lidar Point Cloud (LPC)"),
        ]:
            d = route_response(i, kind)
            if d.get("error") and d["error"] not in ["403", "SSLError", "401"]:
                get(
                    f"route-{i}-{kind}-retry",
                    e.TNM,
                    {
                        "datasets": ds,
                        "bbox": ",".join(map(str, query_bounds(i))),
                        "max": 1000,
                        "outputFormat": "JSON",
                    },
                )


def two_controls(controls):
    return e.accepted(
        [
            dict(id=tuple(c["bounds"]), **e.compare(c["reference"], c["observed"]))
            for c in controls
        ]
    )


def prior_controls():
    return {
        k: {
            "accepted": two_controls(v["controls"]),
            "deltas": [e.compare(c["reference"], c["observed"]) for c in v["controls"]],
        }
        for k, v in evidence("rank_mt61/deerlodge")["msl"]["projects"].items()
    }


def site(i, features):
    key = IDS[i]
    r = source[key]
    folder, required, missing, label = PRIOR[i]
    p, c, b = footprint(r)
    n, count = mask_counter(p, c)
    box = query_bounds(i)
    d = {
        "id": key,
        "label": label,
        "plot": r["snowrecon_id"],
        "fit": fit(r, i == 12),
        "closed": CLOSED,
        "prior": {
            "source": folder,
            "required": required,
            "missing": missing,
            "grid_m": 3 if i in [3, 4, 5, 9] else 1 if required else None,
        },
        "query": box,
        "footprint_query": b,
        "epsg": c,
        "required": n,
        "reason": NOTES[i],
        "not_checked": {},
    }
    dates = []
    for kind in ["dem", "lpc"]:
        groups = tnm_groups(i, kind, count, n)
        if isinstance(groups, dict):
            d["not_checked"][kind] = e.TNM
            groups = []
        d[kind] = groups
        if groups:
            for g in groups:
                dates.extend(g["dates"])
                g["after_closure"] = max(g["dates"]) > CLOSED
                if kind == "dem":
                    baseline = "".join(
                        t.read_text()
                        for t in (ROOT / "data" / ("snowrecon_us_" + folder)).glob(
                            "*.json"
                        )
                    )
                    g["previously_indexed"] = all(
                        j["tile"] in baseline for j in g["products"]
                    )
                    assert g["previously_indexed"] or not g["coverage_cells"], g[
                        "project"
                    ]
    d["newest_publication"] = max(dates, default=None)
    d["route_checks"] = (
        {
            k: (route_response(i, k) or {}).get("error", "checked")
            for k in ["dem", "lpc"]
        }
        if i != 12
        else {}
    )
    d["lidar_recheck"] = {
        "status": "no_new_product",
        "date": (W / "date").read_text().strip(),
        "sources": [
            "TNM DEM",
            "TNM LPC",
            "EPT mirror",
            "WA DNR" if i < 9 else "MSL" if i < 12 else "DGGS",
        ],
    }
    assert not dates or max(dates) <= CLOSED
    d["ept"] = []
    for name, geo in features:
        if geo.intersects(sh.box(*box)):
            cells = count([geo])
            d["ept"].append(
                {
                    "project": name,
                    "cells": cells,
                    "coverage_pct": 100 * cells / n,
                    "published": None,
                }
            )
    if i < 9:
        d["state"] = {
            "not_checked": e.PORTALS["wa"],
            "error": read(W / "wa").get("error", "review portal response"),
        }
        d["not_checked"]["state"] = e.PORTALS["wa"]
    elif i < 12:
        d["state"] = msl(i, count, n)
    else:
        hits = read(W / "hits")
        projects = read(W / "projects")
        if not isinstance(hits, list) or not isinstance(projects, list):
            d["state"] = {"not_checked": "https://elevation.alaska.gov/"}
            return d
        lidar = {p["ID"] for p in projects if p["category"] == "lidar"}
        d["state"] = [
            {
                "project": h["project_name"],
                "dataset": h["dataset_name"],
                "lidar": h["project_id"] in lidar,
            }
            for h in hits
        ]
        assert not any(x["lidar"] for x in d["state"])
    return d


def halves(i, kind):
    x, y, X, Y = query_bounds(i)
    ds = {
        "dem": "Digital Elevation Model (DEM) 1 meter",
        "lpc": "Lidar Point Cloud (LPC)",
    }[kind]
    for j, box in enumerate([(x, y, (x + X) / 2, Y), ((x + X) / 2, y, X, Y)]):
        get(
            f"half-{i}-{kind}-{j}",
            e.TNM,
            {
                "datasets": ds,
                "bbox": ",".join(map(str, box)),
                "max": 100,
                "outputFormat": "JSON",
            },
        )


def check_disposition(d):
    """Fail closed on any index change requiring a fresh control or terrain review."""
    for group in d["dem"]:
        assert not group["after_closure"] and all(
            t["updated"] <= CLOSED for t in group["products"]
        )
        group["decision"] = (
            "already tested" if group["previously_indexed"] else "outside footprint"
        )
    for group in d["lpc"]:
        name = group["project"]
        if not group["at_least_99"]:
            decision = "below 99% envelope coverage"
        elif name == "MT_DNRCphase1_6_2018":
            assert not evidence("nv_mt_lidar/jefferson")["gate_passed"]
            decision = "previously tested, ground control failed"
        elif name in {
            "OR_Western_6_D23",
            "ARRA_WA_PIERCECO_2010",
            "WA_MTRAINIER_2002",
            "WA_LEWIS_2003",
            "MT_StatewideP6_4_D24",
        }:
            decision = "different survey, ineligible for same-project LAZ fill"
        else:
            raise ValueError("Review untested point source " + name)
        group["decision"] = decision
    for group in d["ept"]:
        assert group["project"] == "WA_CentralWildfire_2_D22" or group["cells"] == 0
    if 9 <= IDS.index(d["id"]) < 12 and isinstance(d["state"], list):
        for g in d["state"]:
            assert not g["available"] or g["project"] in {
                "DEERLODGE_2019_DLcnty",
                "POWELL_2019_Powellcnty",
                "JEFFERSON_2018_JEcnty",
            }


def publish():
    access = read(ROOT / "docs/snowrecon_access.json")
    catalog = read(W / "aws")
    if "error" in catalog and (W / "ept").exists():
        catalog = read(W / "ept")
    features = [
        (r["properties"]["name"], sh.make_valid(sh.geometry.shape(r["geometry"])))
        for r in catalog.get("features", [])
    ]
    out = []
    controls = prior_controls()
    assert not any(control["accepted"] for control in controls.values())
    for i in range(len(IDS)):
        d = site(i, features)
        if "features" not in catalog:
            d["not_checked"]["ept"] = e.PORTALS["aws"]
        if isinstance(d["state"], dict):
            d["not_checked"]["state"] = d["state"]["not_checked"]
        check_disposition(d)
        d["travel_km"] = travel(d["plot"], access)
        out.append(d)
        # Only disposable index responses live here. Never remove shared tiles.
        for pattern in (
            [f"{i}-*", f"half-{i}-*", f"route-{i}-*"] if "--clean" in sys.argv else []
        ):
            for item in W.glob(pattern):
                if item.name in {
                    json.loads(l)["key"] for l in (W / "meter").read_text().splitlines()
                }:
                    item.unlink()
        print(i, d["newest_publication"], d["ept"], flush=True)
    ut = backup()
    for r in ut["sites"]:
        r["travel_km"] = travel(r["id"], access)
    logs = [json.loads(l) for l in (W / "meter").read_text().splitlines()]
    sources = {
        "tnm": e.TNM,
        "ept": e.PORTALS["aws"],
        "ept_error": read(W / "aws").get("error"),
        "mirror": e.PORTALS["index"],
        "wa": e.PORTALS["wa"],
        "msl": e.MT,
        "tiles": MSLT,
        "dggs": DGGS,
        "alaska": "https://elevation.alaska.gov/query.json",
    }
    result = {
        "sites": out,
        "utah": ut,
        "controls": controls,
        "sources": sources,
        "meter": {
            "log": logs,
            "bytes": sum(l["bytes"] for l in logs),
            "minimum_free": min(l["free"] for l in logs),
        },
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "index.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    W = Path(sys.argv[1])
    W.mkdir(exist_ok=True)
    source = rows()
    if sys.argv[2] == "collect":
        collect()
        supplementary()
        for i in range(13):
            for k in ["dem", "lpc"]:
                if read(W / f"{i}-{k}-0").get("error") not in [
                    None,
                    "403",
                    "401",
                    "SSLError",
                ]:
                    retry(i, k)
        route_indexes()
        retry_routes()
        for i in range(12):
            for k in ["dem", "lpc"]:
                if route_response(i, k).get("error") == "504":
                    halves(i, k)
    elif sys.argv[2] == "publish":
        publish()
    else:
        raise ValueError("collect or publish")
