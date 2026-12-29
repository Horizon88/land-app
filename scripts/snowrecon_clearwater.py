"""Clearwater and Latah R0 timber screen. Run fits before build."""

from collections import Counter
from itertools import combinations
import json
import re
import sys

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
import shapely as sh
from shapely.ops import transform

import snowrecon_bigbelt as belt
from snowrecon_bigbelt import mt, swan, us
from snowrecon_inputs import stamped

OUT = mt.OUT.parent / "clearwater"
CACHE = mt.CACHE / "clearwater"
WINDOWS = {
    "dworshak-north": (46.78, -115.95),
    "headquarters": (46.62, -115.80),
    "elk-river": (46.78, -116.15),
    "pierce": (46.46, -115.80),
    "bovill": (46.86, -116.35),
}
SERVICES = {
    "Clearwater": (
        "https://services2.arcgis.com/bkAz0G7Qq4dmkYCg/arcgis/rest/services/ParcelOwnership_view/FeatureServer/3",
        "PARCEL_ID,ACRES,ClassCd,PropClsDes",
    ),
    "Latah": (
        "https://services6.arcgis.com/MzNRwfxJp71yxjQd/arcgis/rest/services/POL_Parcels/FeatureServer/3",
        "PARCEL_ID",
    ),
}
COUNTIES = {"Clearwater": "16035", "Latah": "16057"}


def footprints():
    areas = {k: sh.box(*mt.bounds(*p)) for k, p in WINDOWS.items()}
    inventory = json.loads((mt.OUT.parents[2] / "tests/garnet_windows.json").read_bytes())
    prior = [sh.box(*b) for group in inventory.values() for b in group["windows"].values()]
    prior.extend(belt.footprints().values())
    prior.extend(sh.box(*mt.bounds(*v)) for v in belt.garnet.WINDOWS.values())
    # #208 Wyoming ranch windows. #162 Nevada is in the pinned inventory.
    prior.extend(sh.box(*mt.bounds(*p)) for p in [(41.95, -110.85), (44.70, -109.55), (44.45, -109.45)])
    if any(a.intersection(b).area for a, b in combinations(areas.values(), 2)) or any(
        a.intersection(b).area for a in areas.values() for b in prior
    ):
        raise ValueError("Overlapping timber windows")
    return areas


def fits():
    areas = footprints()
    table = {}
    for k, p in WINDOWS.items():
        f = us.floor(*p)
        table[k] = dict(
            center=list(p),
            bounds=list(areas[k].bounds),
            **{n: f[n] for n in ("n", "r2", "floor_m", "se_m", "basis")},
        )
    return table


def parcels(name, county):
    area = footprints()[name]
    url, fields = SERVICES[county]
    params = dict(
        geometry=",".join(map(str, area.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where="1=1",
    )
    path = CACHE / f"{name}-{county}.json"
    if path.exists():
        data = json.loads(path.read_bytes())
    else:
        count = mt.query(url, dict(params, f="json", returnCountOnly="true"))["count"]
        rows = []
        for offset in range(0, count, 2000):
            page = mt.query(
                url,
                dict(
                    params,
                    f="geojson",
                    outFields=fields,
                    orderByFields="FID ASC" if county == "Clearwater" else "OBJECTID ASC",
                    resultOffset=offset,
                    resultRecordCount=2000,
                ),
            )
            for f in page["features"]:
                if set(f["properties"]) != set(fields.split(",")):
                    raise ValueError("Unexpected parcel fields")
                rows.append(dict(properties=f["properties"], geometry=f["geometry"]))
        data = dict(count=count, features=rows, query=params)
    rows = data["features"]
    if data["query"] != params or data["count"] != len(rows):
        raise ValueError("Parcel page parity " + name)
    if any(
        set(f) != {"properties", "geometry"} or set(f["properties"]) != set(fields.split(",")) for f in rows
    ):
        raise ValueError("Unexpected parcel fields")
    if not path.exists():
        mt.save(path, data)
    return rows


PAD_URL = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__c1%2Fb6%2F23%2Fc1b623d4bbfb5653a3ae1e0968cc5176f6a8e322"
PAD_SHA = "955f4e2d388a6869223eddfb9a0dea8a5207a6dc4139be494bd6adaf2495a2ad"
ROADS = ("16035", "16057", "16049", "16079")
PRODUCT = "docs/snowrecon_us/clearwater/index.json"


def public_land(area):
    archive = CACHE / "id.zip"
    mt.fetch((archive, PAD_URL))
    if us.file_digest(archive) != PAD_SHA:
        raise ValueError("Unexpected Idaho fee inventory")
    albers = belt.Transformer.from_crs(4326, "ESRI:102039", always_xy=True).transform
    meta, _, geometry, fields = belt.read(
        f"/vsizip/{archive}/PADUS4_0_StateID.gdb",
        layer="PADUS4_0Fee_State_ID",
        bbox=transform(albers, area.envelope.buffer(0.10)).bounds,
        columns=["Own_Type", "Mang_Name"],
    )
    return fee_trees(meta, geometry, fields)


def fee_trees(meta, geometry, fields):
    """Keep every non-PVT fee class, with a separate USFS adjacency index."""
    project = belt.Transformer.from_crs(meta["crs"], mt.CRS, always_xy=True).transform
    labels = dict(zip(meta["fields"], fields))
    public, usfs = [], []
    for g, kind, manager in zip(geometry, labels["Own_Type"], labels["Mang_Name"]):
        if kind == "PVT":
            continue
        p = sh.make_valid(transform(project, sh.from_wkb(g)))
        public.extend(sh.get_parts(p))
        if manager == "USFS":
            usfs.extend(sh.get_parts(p))
    if not public:
        raise ValueError("No public polygons")
    return sh.STRtree(public), sh.STRtree(usfs)


def roads(area, codes):
    lines = []
    for code in codes:
        file = f"tl_2025_{code}_roads.zip"
        mt.fetch((mt.CACHE / file, swan.TIGER + "ROADS/" + file))
        lines.extend(g for a, g in belt.tiger(file, area) if a["MTFCC"] in ("S1100", "S1200", "S1400"))
    if not lines:
        raise ValueError("No TIGER roads")
    return sh.STRtree(lines)


def counts():
    return Counter(
        dict.fromkeys(
            (
                "records",
                "screened",
                "private",
                "public",
                "tribal",
                "above_floor",
                "in_mask",
                "singles",
                "assemblies",
                "road_reject",
                "relief_reject",
                "invalid",
                "routed",
                *swan.TIERS,
            ),
            0,
        )
    )


def route(ds, lots, names, shapes, tree, public, usfs, name, stats, state):
    cards = []
    rejected = None
    for group in mt.assemblies(lots):
        if len(group) > 3:
            continue
        stats["singles" if len(group) == 1 else "assemblies"] += 1
        p = sh.union_all([lots[k] for k in group])
        if p.geom_type != "Polygon" or not p.is_valid:
            stats["invalid"] += 1
            continue
        road = p.distance(tree.geometries[tree.nearest(p)])
        if road > us.CFG["road_limit_m"]:
            stats["road_reject"] += 1
            continue
        w = geometry_window(ds, [p])
        tile = ds.read(1, window=w)
        samples = tile[geometry_mask([p], tile.shape, ds.window_transform(w), invert=True)]
        if not samples.size or not np.isfinite(samples).all():
            stats["invalid"] += 1
            continue
        drop = float(samples.max()) - float(samples.min())
        if drop < us.screening_relief_m():
            stats["relief_reject"] += 1
            continue
        stats["routed"] += 1
        county = ", ".join(sorted({names[k] for k in group}))
        row = belt.measure(ds, p, group, name, county, road, public, usfs, drop)
        row.update(
            area=county + ", " + state,
            winter_status="unknown",
            snowrecon_id="CW-" + state + "-" + row["parcel"].replace("+", "-"),
        )
        stats[row["tier"]] += 1
        if row["tier"] == "fail":
            stats["bind_" + row["binding_gate"]] += 1
            if rejected and row["score"] <= rejected["score"]:
                continue
            rejected = row
        else:
            cards.append(row)
        row.update(
            geometry=transform(mt.inverse, p).__geo_interface__, neighbors=swan.neighbors(shapes, group, p)
        )
    if rejected:
        cards.append(rejected)
    return cards


def screen(name, area, public, usfs):
    stats = counts()
    sources = (
        ["Latah"] if name == "bovill" else ["Clearwater", "Latah"] if name == "elk-river" else ["Clearwater"]
    )
    counties = {a["GEOID"]: p for a, p in belt.tiger("tl_2025_us_county.zip", area)}
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, area)])
    fit = us.floor(*WINDOWS[name])
    with rasterio.open(mt.grid(name, WINDOWS[name])) as ds:
        zone = transform(mt.project, area)
        z = ds.read(1)
        mask = mt.relief_mask(
            np.where(geometry_mask([zone], z.shape, ds.transform, invert=True), z, np.nan), fit
        )
        lots, names, shapes = {}, {}, []
        for county in sources:
            records = parcels(name, county)
            stats["records"] += len(records)
            freq = Counter(f["properties"]["PARCEL_ID"] for f in records)
            for f in records:
                pid = f["properties"]["PARCEL_ID"]
                if not f["geometry"]:
                    continue
                g = sh.geometry.shape(f["geometry"])
                if not g.is_valid or g.is_empty:
                    continue
                p = swan.project(g)
                shapes.append((pid, p))
                if (
                    not re.fullmatch("[A-Z0-9]{14}", pid or "")
                    or freq[pid] != 1
                    or p.geom_type != "Polygon"
                    or not area.contains(g.centroid)
                    or not sh.box(*ds.bounds).contains(p.buffer(1050))
                ):
                    continue
                if not counties[COUNTIES[county]].covers(p.centroid):
                    continue
                stats["screened"] += 1
                if len(tribes.query(p, predicate="intersects")):
                    stats["tribal"] += 1
                    continue
                if any(not p.touches(public.geometries[i]) for i in public.query(p, predicate="intersects")):
                    stats["public"] += 1
                    continue
                stats["private"] += 1
                w = geometry_window(ds, [p])
                t = z[w.toslices()]
                inside = geometry_mask([p], t.shape, ds.window_transform(w), invert=True)
                if (t[inside] >= fit["floor_m"]).any():
                    stats["above_floor"] += 1
                if not (inside & mask[w.toslices()]).any():
                    continue
                if pid in lots:
                    raise ValueError("Repeated parcel")
                lots[pid] = p
                names[pid] = county
        stats["in_mask"] = len(lots)
        print(name, stats, flush=True)
        cards = route(ds, lots, names, shapes, roads(area, ROADS), public, usfs, name, stats, "ID")
    print(name, stats, flush=True)
    return dict(stats=stats, rows=cards)


def idaho():
    if fits() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish fits first")
    for file, sub in [(swan.TRIBES, "AIANNH"), ("tl_2025_us_county.zip", "COUNTY")]:
        mt.fetch((mt.CACHE / file, swan.TIGER + sub + "/" + file))
    for k in sorted({tile for p in WINDOWS.values() for tile in mt.tiles(mt.bounds(*p))}):
        f = mt.CACHE / "dem" / f"USGS_13_{k}.tif"
        mt.fetch((f, mt.AWS + k + "/" + f.name))
    areas = footprints()
    land = public_land(sh.union_all(list(areas.values())))
    for k, a in areas.items():
        mt.save(CACHE / (k + "-screen.json"), screen(k, a, *land))


def publish():
    import snowrecon_clearwater_mt as backup

    grid = json.loads((OUT / "mt-fits.json").read_bytes())["rows"]
    cells = [r for r in grid if r["inside"] and r["floor_m"] is not None]
    masks = []
    for r in cells:
        key = str(r["cell"])
        info = json.loads((backup.WORK / (key + ".json")).read_bytes())
        if info["sha256"] != us.file_digest(backup.MASKS / (key + ".bin")):
            raise ValueError("Mask checksum")
        masks.append(info)
    mt.save(OUT / "mt-mask.json", dict(rows=masks))
    montana = json.loads((backup.WORK / "screen.json").read_bytes())
    tiles = set(montana["tiles"])
    tiles.update("USGS_13_" + k + ".tif" for r in cells for k in backup.sources(r))
    tiles.update("USGS_13_" + k + ".tif" for p in WINDOWS.values() for k in mt.tiles(mt.bounds(*p)))
    mt.save(
        OUT / "sources.json",
        dict(
            dem={k: us.file_digest(mt.CACHE / "dem" / k) for k in sorted(tiles)},
            pad_id=PAD_SHA,
            pad_mt=belt.PAD_SHA,
        ),
    )
    results = {k: json.loads((CACHE / (k + "-screen.json")).read_bytes()) for k in WINDOWS}
    results["montana"] = montana
    totals = Counter()
    windows = {}
    rows = []
    for k, run in results.items():
        stats = run["stats"]
        if k == "montana":
            stats.pop("above_floor", None)
            # One rejected example for the sweep as a whole.
            failed = [r for r in run["rows"] if r["tier"] == "fail"]
            run["rows"] = [r for r in run["rows"] if r["tier"] != "fail"]
            if failed:
                run["rows"].append(max(failed, key=lambda r: r["score"]))
        for r in run["rows"]:
            if r["tier"] not in ("pass", "fail"):
                key = "binding_" + r["binding_gate"]
                stats[key] = stats.get(key, 0) + 1
        for key, n in list(stats.items()):
            if key.startswith("bind_"):
                stats["binding_" + key[5:]] = stats.get("binding_" + key[5:], 0) + n
        totals.update(stats)
        windows[k] = dict(stats, passes=stats["pass"], distinct_pass_sites=len(swan.pass_sites(run["rows"])))
        rows.extend(run["rows"])
    rows.sort(key=lambda r: (swan.TIERS.index(r["tier"]), r["zone"] == "montana", -r["score"], r["parcel"]))
    sites = swan.pass_sites(rows)
    summary = dict(screened=totals["screened"], passes=totals["pass"], distinct_pass_sites=len(sites))
    totals.pop("above_floor", None)
    mt.save(
        OUT / "report.json",
        dict(
            windows=windows, totals=totals, sites=sites, tiers={k: totals[k] for k in swan.TIERS}, **summary
        ),
    )
    check_geometry(rows)
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, sh.box(-117, 44, -109, 49.2))])
    if any(len(tribes.query(swan.project(r["geometry"]), predicate="intersects")) for r in rows):
        raise ValueError("Tribal intersection")
    mt.save(OUT / "index.json", stamped(PRODUCT, dict(rows=rows, **summary)))
    print(totals, len(sites))


def check_masks(folder):
    import zlib
    from snowrecon_clearwater_mt import GRID

    sources = json.loads((folder / "sources.json").read_bytes())
    if (
        set(sources) != {"dem", "pad_id", "pad_mt"}
        or sources["pad_id"] != PAD_SHA
        or sources["pad_mt"] != belt.PAD_SHA
        or not sources["dem"]
        or not all(
            re.fullmatch(r"USGS_13_n4[5-9]w11[0-7]\.tif", k) and re.fullmatch("[0-9a-f]{64}", v)
            for k, v in sources["dem"].items()
        )
    ):
        raise ValueError("DEM manifest")

    def rows(name):
        d = json.loads((folder / name).read_bytes())
        if set(d) != {"rows"}:
            raise ValueError("Unexpected metadata")
        return d["rows"]

    fits = rows("mt-fits.json")
    if [(r["lat"], r["lon"]) for r in fits] != GRID:
        raise ValueError("Grid centers")
    for i, r in enumerate(fits):
        if (
            set(r) != set("cell lat lon inside n r2 floor_m se_m".split())
            or r["cell"] != i
            or not all(v is None or isinstance(v, (int, float)) and np.isfinite(v) for v in r.values())
        ):
            raise ValueError("Grid metadata")
    expected = {r["cell"] for r in fits if r["inside"] and r["floor_m"] is not None}
    masks = folder / "masks"
    if {p.name for p in masks.iterdir()} != {str(k) + ".bin" for k in expected}:
        raise ValueError("Mask files")
    for r in rows("mt-mask.json"):
        expected.remove(r["cell"])
        path = masks / (str(r["cell"]) + ".bin")
        if (
            set(r) != set("cell shape affine high query_cells sha256".split())
            or r["shape"] != [3456, 4320]
            or len(r["affine"]) != 6
            or not all(np.isfinite(x) for x in r["affine"])
            or not 0 <= r["query_cells"] <= r["high"]
            or us.file_digest(path) != r["sha256"]
        ):
            raise ValueError("Mask metadata")
        raw = zlib.decompress(path.read_bytes())
        if (
            len(raw) * 8 != np.prod(r["shape"])
            or np.unpackbits(np.frombuffer(raw, "uint8")).sum() != r["high"]
        ):
            raise ValueError("Mask pixels")
    if expected:
        raise ValueError("Missing masks")


def check_geometry(rows):
    import snowrecon_clearwater_mt as backup

    old = backup.existing()
    areas = footprints()
    seen = set()
    for r in rows:
        p = swan.project(r["geometry"])
        lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
        if (
            p.geom_type != "Polygon"
            or not sh.geometry.shape(r["geometry"]).is_valid
            or not sh.geometry.shape(r["neighbors"]).is_valid
            or abs(p.area - r["m2"]) > 0.01
            or abs(lat - r["lat"]) > 1e-8
            or abs(lon - r["lon"]) > 1e-8
            or r["parcel"] in seen
            or old.intersection(r["parcel"].split("+"))
            or (r["zone"] != "montana" and not areas[r["zone"]].covers(sh.Point(lon, lat)))
        ):
            raise ValueError("Invalid Clearwater geometry")
        seen.add(r["parcel"])
    print("Checked Clearwater outlines", len(rows))


def build():
    import snowrecon_clearwater_mt as backup

    idaho()
    backup.masks()
    backup.fetch()
    backup.screen()
    publish()


if __name__ == "__main__":
    {"fits": lambda: mt.save(OUT / "fits.json", fits()), "build": build, "publish": publish}[sys.argv[1]]()
