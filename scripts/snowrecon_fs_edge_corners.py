"""Unseeded PAD-US fee-edge search. Comparison values stay in memory."""

import gzip
import hashlib
import json
import math
import re
import shutil
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import fiona
import numpy as np
import pyogrio
import rasterio as rio
import requests
import shapely as sh
from affine import Affine
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
from shapely.ops import transform

import snowrecon_access as travel
import snowrecon_lidar_west as west
import snowrecon_owner_blocks as ob
import snowrecon_us_rules as rules
from snowrecon_owner_blocks import ROOT, mt, us
from snowrecon_public_contact import public_contact

W = ROOT / ".west/edge"
OUT = ROOT / "docs/snowrecon_us/fs-edge"
SRC = {
    "id": (
        "payette",
        "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7",
        "PARCEL_ID,County,PUBLIC_STD",
        "OWNER1,OWNER2",
    ),
    "wy": (
        "wy-ranch",
        "https://services3.arcgis.com/r0iJ85SKZ4zAzz3P/arcgis/rest/services/Wyoming_Parcels_for_2026/FeatureServer/0",
        "parcelnb,jurisdicti",
        "ownername1,ownername2",
    ),
}
xy = Transformer.from_crs(4326, 5070, always_xy=True).transform
ll = Transformer.from_crs(5070, 4326, always_xy=True).transform


def read(p):
    return json.loads(p.read_bytes())


def save(p, o):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(json.dumps(o, separators=(",", ":"), allow_nan=False) + "\n")


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


def cells(st):
    deck = st + "-sweep"
    changes = {
        r["cell"]: r["after"]
        for r in read(ROOT / "data/snowrecon_us_awdb_impact.json")["other_r0_grids"]
        if r["deck"] == deck
    }
    for a in read(OUT.parent / deck / "fits.json")["rows"]:
        if a["inside"] and a["floor_m"] is not None:
            if a["cell"] in changes:
                a.update(changes[a["cell"]], shifted=True)
            yield a


def box(a):
    x, y = a["lon"], a["lat"]
    return transform(xy, sh.segmentize(sh.box(x - 0.2, y - 0.16, x + 0.2, y + 0.16), 0.005))


def pad(st):
    code = st.upper()
    z = mt.CACHE / SRC[st][0] / f"PADUS4_0_State_{code}_GDB.zip"
    meta, _, geoms, columns = pyogrio.raw.read(
        f"/vsizip/{z}/PADUS4_0_State{code}.gdb",
        layer=f"PADUS4_0Fee_State_{code}",
        columns=["Own_Type", "Mang_Name"],
    )
    fields = dict(zip(meta["fields"], columns))
    own, mgr = fields["Own_Type"], fields["Mang_Name"]
    print(st, len(geoms), Counter(mgr).most_common(6), flush=True)
    return sh.from_wkb(geoms), own, mgr


def prep(st):
    guard()
    g, own, mgr = pad(st)
    tree = sh.STRtree(g[mgr == "USFS"])
    for a in cells(st):
        path = W / st / (str(a["cell"]) + ".wkb")
        if path.exists():
            continue
        b = box(a)
        ext = b.buffer(200).envelope
        gs = tree.geometries[tree.query(ext)]
        forest = sh.union_all([sh.clip_by_rect(p, *ext.bounds).buffer(0) for p in gs])
        line = forest.boundary.intersection(b) if not forest.is_empty else sh.LineString()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(line.wkb)
        print(st, a["cell"], line.length, flush=True)


def query(st, **params):
    for i in range(4):
        try:
            r = requests.post(SRC[st][1] + "/query", data={"where": "1=1", "f": "json", **params}, timeout=60)
            r.raise_for_status()
            d = r.json()
            if "error" not in d:
                return d
        except requests.RequestException:
            pass
        time.sleep(i + 1)
    raise RuntimeError("service error")


def batches(line, size=2500):
    paths = []
    n = 0
    for part in sh.get_parts(line):
        if not part.length:
            continue
        coords = sh.get_coordinates(part).round(4).tolist()
        for i in range(0, len(coords) - 1, size - 1):
            piece = coords[i : i + size]
            if n + len(piece) > size:
                yield paths
                paths = []
                n = 0
            paths.append(piece)
            n += len(piece)
    if paths:
        yield paths


def inventory(job):
    st, a = job
    p = W / st / str(a["cell"])
    if p.with_suffix(".counts").exists():
        return
    guard()
    line = sh.from_wkb(p.with_suffix(".wkb").read_bytes())
    records = []
    for paths in batches(line, 400 if st == "id" and a["cell"] == 151 else 2500):
        geom = json.dumps(dict(paths=paths, spatialReference=dict(wkid=5070)), separators=(",", ":"))
        args = dict(
            geometry=geom,
            geometryType="esriGeometryPolyline",
            inSR=5070,
            distance=50,
            units="esriSRUnit_Meter",
            spatialRel="esriSpatialRelIntersects",
        )
        # ArcGIS rejected the multipart polyline for this cell. Send its actual 50 m polygon.
        if st == "id" and a["cell"] == 151:
            buffered = sh.MultiLineString(paths).buffer(50)
            rings = [list(r.coords) for g in sh.get_parts(buffered) for r in [g.exterior, *g.interiors]]
            args = dict(
                geometry=json.dumps(dict(rings=rings, spatialReference=dict(wkid=5070))),
                geometryType="esriGeometryPolygon",
                inSR=5070,
                spatialRel="esriSpatialRelIntersects",
            )
        n = query(st, **args, returnCountOnly="true")["count"]
        ids = sorted(query(st, **args, returnIdsOnly="true")["objectIds"] or []) if n else []
        if n != len(set(ids)):
            raise ValueError("count mismatch")
        records.append(dict(count=n, ids=ids))
    save(p.with_suffix(".counts"), records)
    print(st, a["cell"], len(records), len({i for r in records for i in r["ids"]}), flush=True)


def jobs(fn):
    def run(job):
        try:
            fn(job)
        except Exception as e:
            raise RuntimeError((job[0], job[1]["cell"])) from e

    with ThreadPoolExecutor(8) as pool:
        list(
            pool.map(
                run,
                [(st, a) for st in SRC for a in cells(st) if (W / st / (str(a["cell"]) + ".wkb")).exists()],
            )
        )


@lru_cache(None)
def basis(st):
    fields = {f["name"] for f in requests.get(SRC[st][1], params={"f": "json"}, timeout=40).json()["fields"]}
    return "same_owner" if set(SRC[st][3].split(",")) <= fields else "contiguity"


def parcel(st, ids, compare=False):
    compare = compare and basis(st) == "same_owner"

    fields = SRC[st][2]
    if compare:
        fields += "," + SRC[st][3]
    for i in range(0, len(ids), 150):
        part = ids[i : i + 150]
        feats = query(
            st,
            f="geojson",
            objectIds=",".join(map(str, part)),
            outFields=fields,
            outSR=4326,
            geometryPrecision=9,
        )["features"]
        if len(feats) != len(part):
            raise ValueError("partial page")
        for f in feats:
            a = f["properties"]
            assert set(a) == set(fields.split(","))
            pid, county = (str(a[k] or "").strip() for k in fields.split(",")[:2])
            token = tuple(x for k in SRC[st][3].split(",") if (x := ob.normalize(a.get(k)))) or None
            if not compare:
                token = ("contiguity",)
            external = bool(a.get("PUBLIC_STD")) or bool(
                token
                and re.search(
                    r"\b(united states|usda|forest service|bureau of land management|state of|tribes?|tribal|national forest|department of|city of|county of|public lands|state land|usfs|blm|wyoming state|u s a)\b",
                    " ".join(token),
                )
            )
            yield dict(
                pid=pid, county=county, public=external, geometry=f["geometry"], basis=basis(st)
            ), token


def classes(job):
    st, a = job
    p = W / st / str(a["cell"])
    if p.with_suffix(".class").exists() or not p.with_suffix(".counts").exists():
        return
    guard()
    ids = sorted({i for r in read(p.with_suffix(".counts")) for i in r["ids"]})
    lots = []
    for v, t in parcel(st, ids, True):
        lots.append(dict(v, comparable=bool(t)))
    assert len(lots) == len(ids)
    save(p.with_suffix(".class"), lots)
    print(st, a["cell"], len(lots), sum(not v["public"] for v in lots), flush=True)


def polygon(g):
    if g.geom_type in ("Polygon", "MultiPolygon") and g.is_valid:
        return g
    return sh.union_all([p for p in sh.get_parts(sh.make_valid(g)) if p.area])


@lru_cache(None)
def layers(st):
    g, own, mgr = pad(st)
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribe = sh.STRtree(
            [transform(xy, sh.geometry.shape(f.geometry)) for f in src.filter(bbox=(-118, 40, -103, 50))]
        )
    return sh.STRtree(sh.get_parts(g[own != "PVT"])), sh.STRtree(sh.get_parts(g[mgr == "USFS"])), tribe


def clip(tree, b):
    return sh.union_all([polygon(sh.clip_by_rect(p, *b.bounds)) for p in tree.geometries[tree.query(b)]])


def inspect_lot(v, trees):
    pid = v["pid"]
    info = dict(pid=pid, county=v["county"], max_z=None, contact_m=None, basis=v.get("basis", "same_owner"))
    if not v["geometry"]:
        return dict(info, outcome="missing_geometry")
    p = polygon(transform(xy, sh.geometry.shape(v["geometry"])))
    if not p.area:
        return dict(info, outcome="no_area")
    info.update(acres=p.area / 4046.8564224)
    fee, forest, tribe = trees
    info.update(contact_m=public_contact(p, forest, 10))
    if v["public"]:
        return dict(info, outcome="public_class")
    if not pid:
        return dict(info, outcome="missing_id")
    if not v["comparable"]:
        return dict(info, outcome="unknown_source_class")
    if len(tribe.query(p, predicate="intersects")):
        return dict(info, outcome="tribal")
    shared = p.intersection(clip(fee, p.buffer(1).envelope))
    if shared.area:
        overlap = ob.overlap(p, shared)
        overlap["bounds_5070"] = overlap.pop("bounds_utm12")
        info["overlap"] = overlap
        if info["basis"] == "contiguity":
            return dict(info, outcome="unverified_strip_class")
        if overlap["status"] != "strip":
            return dict(info, outcome="public_overlap")
        p = polygon(p.difference(shared))
    if not p.area:
        return dict(info, outcome="no_private_area")
    info["shape"] = p.wkb_hex
    return info


def screen(job):
    st, a = job
    p = W / st / str(a["cell"])
    if p.with_suffix(".land").exists():
        return
    if not p.with_suffix(".class").exists():
        return
    guard()
    rows = read(p.with_suffix(".class"))
    result = []
    if rows:
        b = box(a).buffer(200).envelope
        fee, forest, tribe = layers(st)
        local = tuple(sh.STRtree(sh.get_parts(clip(t, b))) for t in (fee, forest)) + (tribe,)
        for v in rows:
            use = (
                local
                if v["geometry"] and b.contains(transform(xy, sh.geometry.shape(v["geometry"])).envelope)
                else (fee, forest, tribe)
            )
            info = inspect_lot(v, use)
            result.append(info)
    save(p.with_suffix(".land"), result)
    print(st, a["cell"], len(rows), sum("shape" in r for r in result), flush=True)


def terrain_files(p):
    x, y, X, Y = p.bounds
    for i in range(math.floor(x), math.ceil(X)):
        for j in range(math.floor(y), math.ceil(Y)):
            yield f"n{j+1}w{-i}"


def ground():
    todo = defaultdict(set)
    for path in [*W.glob("*/*.land"), *W.glob("*/*.blocks")]:
        for a in (
            read(path)
            if path.suffix == ".land"
            else [r for b in read(path) for r in b.get("lots", {}).values()]
        ):
            if "shape" not in a:
                continue
            geo = transform(ll, sh.from_wkb(a["shape"]).envelope.buffer(100))
            for tile in terrain_files(geo):
                todo[tile].add(geo.bounds)

    def fetch_tile(tile):
        dest = W / "dem" / tile
        dest.mkdir(exist_ok=True, parents=True)
        name = f"USGS_13_{tile}.tif"
        f = mt.CACHE / "dem" / name
        try:
            with rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_MAX_RETRY="4",
                GDAL_HTTP_TIMEOUT="40",
                GDAL_HTTP_MULTIRANGE="YES",
                VSI_CACHE=False,
            ), rio.open(str(f) if f.exists() else "/vsicurl/" + mt.AWS + tile + "/" + name) as src:
                if not f.exists() and src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG":
                    raise ValueError("not COG")
                wins = set()
                for b in todo[tile]:
                    w = src.window(*b)
                    wins.update(
                        (i, j)
                        for i in range(
                            max(0, int(w.row_off // 512)),
                            min(math.ceil(src.height / 512), math.ceil((w.row_off + w.height) / 512)),
                        )
                        for j in range(
                            max(0, int(w.col_off // 512)),
                            min(math.ceil(src.width / 512), math.ceil((w.col_off + w.width) / 512)),
                        )
                    )
                for i, j in sorted(wins):
                    path = dest / f"{i}-{j}.tif"
                    if path.exists():
                        continue
                    guard()
                    w = rio.windows.Window(j * 512, i * 512, 512, 512).intersection(
                        rio.windows.Window(0, 0, src.width, src.height)
                    )
                    z = src.read(1, window=w, masked=True).filled(np.nan)
                    with rio.open(
                        path,
                        "w",
                        driver="GTiff",
                        width=z.shape[1],
                        height=z.shape[0],
                        count=1,
                        crs=src.crs,
                        transform=src.window_transform(w),
                        nodata=np.nan,
                        dtype="float32",
                    ) as dst:
                        dst.write(z, 1)
                print(tile, len(wins), flush=True)
        except Exception as e:
            print("ERROR", tile, str(e)[:130], flush=True)

    print("tiles", len(todo), flush=True)
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(fetch_tile, sorted(todo, key=lambda t: -len(todo[t]))))


@lru_cache(None)
def mosaics():
    paths = sorted((W / "dem").glob("*/*.tif"))
    bounds = []
    for path in paths:
        with rio.open(path) as src:
            bounds.append(sh.box(*src.bounds))
    return paths, sh.STRtree(bounds)


def elevation(p):
    b = transform(ll, p.envelope.buffer(55)).bounds
    paths, tree = mosaics()
    files = [paths[i] for i in sorted(tree.query(sh.box(*b)))]
    data, t = merge(files, bounds=b, nodata=np.nan, masked=True)
    return data[0].filled(np.nan), t


def heights():
    for st in SRC:
        for a in cells(st):
            path = W / st / str(a["cell"])
            if path.with_suffix(".high").exists():
                continue
            rows = read(path.with_suffix(".land"))
            threshold = a["floor_m"] + us.CFG["minimum_vertical_m"]
            for r in rows:
                r["threshold_m"] = threshold
                if "shape" not in r:
                    continue
                p = sh.from_wkb(r["shape"])
                z, t = elevation(p)
                inside = geometry_mask([transform(ll, p)], z.shape, t, invert=True)
                if not inside.any():
                    r.update(outcome="no_pixel", area_m2=p.area)
                    continue
                if not np.isfinite(z[inside]).all():
                    raise ValueError((st, a["cell"], r["pid"], "incomplete DEM"))
                r["max_z"] = float(z[inside].max())
                r["outcome"] = (
                    "no_contact"
                    if r["contact_m"] <= 0
                    else "below_floor_plus_150" if r["max_z"] < threshold else "high_corner"
                )
            save(path.with_suffix(".high"), rows)
            print(st, a["cell"], Counter(v["outcome"] for v in rows), flush=True)


def rings(job):
    st, a = job
    p = W / st / str(a["cell"])
    if p.with_suffix(".blocks").exists():
        return
    roots = [r for r in read(p.with_suffix(".high")) if r["outcome"] == "high_corner"]
    if not roots:
        save(p.with_suffix(".blocks"), [])
        return
    guard()
    seeds = [(r, transform(ll, sh.from_wkb(r["shape"]))) for r in roots]
    seen = set()
    lots = {}
    names = {}
    objs = {}
    excluded = {}
    done = set()
    parity = []
    todo = [g for _, g in seeds]
    while todo:
        guard()
        ids = set()
        for g in sh.get_parts(sh.union_all([v.envelope.buffer(0.0001) for v in todo])):
            args = dict(inSR=4326, geometryType="esriGeometryEnvelope", geometry=",".join(map(str, g.bounds)))
            n = query(st, **args, returnCountOnly="true")["count"]
            batch = set(query(st, **args, returnIdsOnly="true")["objectIds"] or [])
            assert n == len(batch)
            parity.append(n)
            ids.update(batch)
        for v, t in parcel(st, sorted(ids - seen), True):
            if not v["pid"] or not v["geometry"]:
                continue
            k = v["county"] + ":" + v["pid"]
            if k in lots:
                excluded[k] = "duplicate_id"
                continue
            lots[k] = polygon(sh.geometry.shape(v["geometry"]))
            names[k] = t
            objs[k] = v
        seen.update(ids)
        graph = ob.edges(lots)
        active = set()
        todo = []
        for r, _ in seeds:
            k = r["county"] + ":" + r["pid"]
            if k not in lots or k in excluded:
                continue
            active.update(ob.component(k, graph, names))
        for k in sorted(active - done):
            done.add(k)
            if not objs[k]["public"]:
                todo.append(lots[k])
        print(st, a["cell"], len(ids), len(active), len(todo), flush=True)
    result = []
    covered = set()
    for r, _ in seeds:
        k = r["county"] + ":" + r["pid"]
        if k in covered:
            continue
        if k not in lots or k in excluded or not names[k]:
            result.append(dict(roots=[k], reason=excluded.get(k, "unresolved_id")))
            continue
        group = ob.component(k, graph, names)
        covered.update(group)
        corners = sorted(group & {v["county"] + ":" + v["pid"] for v in roots})
        members = {}
        for i in sorted(group):
            details = inspect_lot(dict(objs[i], comparable=bool(names[i])), layers(st))
            if i in excluded:
                details["outcome"] = excluded[i]
            members[i] = dict(details, neighbors=sorted(graph[i]), same=sorted(group & graph[i]))
        result.append(dict(roots=corners, lots=members, query_counts=parity))
    save(p.with_suffix(".blocks"), result)


def build():
    list(map(layers, SRC))
    jobs(rings)


def roadfile(code):
    name = f"tl_2025_{code}_roads.zip"
    if (mt.CACHE / name).exists():
        return mt.CACHE / name
    p = W / name
    if not p.exists():
        guard()
        res = requests.get("https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name, timeout=50)
        res.raise_for_status()
        assert res.content.startswith(b"PK")
        p.write_bytes(res.content)
    return p


@lru_cache(None)
def roads(code):
    _, _, g, _ = pyogrio.raw.read(
        "/vsizip/" + str(roadfile(code)), columns=["MTFCC"], where="MTFCC IN ('S1100','S1200','S1400')"
    )
    assert len(g) > 0
    return sh.STRtree(sh.transform(sh.from_wkb(g), lambda a: np.column_stack(xy(*a.T))))


@lru_cache(None)
def counties():
    return [(k, transform(xy, g)) for k, g in west.counties() if k[:2] in ("16", "56")]


def distance(p):
    d = math.inf
    for k, g in sorted(counties(), key=lambda v: v[1].distance(p)):
        if g.distance(p) > d:
            break
        tree = roads(k)
        d = min(d, p.distance(tree.geometries[tree.nearest(p)]))
    return d


def active_groups(b):
    valid = {k for k, v in b.get("lots", {}).items() if "shape" in v}
    graph = {k: set(b["lots"][k]["same"]) & valid for k in valid}
    return ob.groups(graph, valid & set(b["roots"]))


def bid(st, keys):
    return st.upper() + "-" + hashlib.sha256("|".join(sorted(keys)).encode()).hexdigest()[:16].upper()


def window(p, r):
    raw, src = elevation(p)
    epsg, poly, inv = west.rt.project(r)
    x, y, X, Y = [
        (math.floor if j < 2 else math.ceil)(v / 10) * 10 for j, v in enumerate(poly.buffer(30).bounds)
    ]
    t = Affine(10, 0, x, 0, -10, Y)
    z = np.full(((Y - y) // 10, (X - x) // 10), np.nan)
    reproject(
        raw,
        z,
        src_transform=src,
        src_crs=4326,
        dst_crs=epsg,
        dst_transform=t,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    mask = geometry_mask([poly], z.shape, t, invert=True)
    if not np.isfinite(z[mask]).all():
        raise ValueError("incomplete layout")
    return z, t, poly, mask, inv


def review(r, m, z, t):
    # #316 checks both paths in grid coordinates, including cell corners.
    inputs = dict(
        drop=m["relief_m"],
        road_m=r["road_m"],
        steep_sustained=m["steep_max_run_m"] >= west.rt.terrain.SUSTAINED_M,
        return_15_25_m=m["return_m"],
        transport=bool(m["cat"]),
        vert_above_floor_m=m["vert_above_floor_m"],
        ski_ac_above_floor=m["reachable_ski_ac"],
        models=us.capacity(m["reachable_ski_ac"], m["reachable_vertical_m"]),
    )
    steep = None
    if (
        inputs["steep_sustained"]
        and m["cat"]
        and m["return_line"]
        and m["cat_steep_cells"] == m["return_steep_cells"] == 0
    ):
        code, p, _ = west.rt.project(r)
        fwd = Transformer.from_crs(4326, code, always_xy=True).transform
        mask = geometry_mask([p], z.shape, t, invert=True)
        steep = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a)))) > 35

        def xyz(route):
            line = []
            for point in route["polyline"]:
                i, j = rio.transform.rowcol(t, *fwd(*point))
                line.append((*(t * (int(j) + 0.5, int(i) + 0.5)), z[i, j]))
            return line

        high = np.unravel_index(np.where(mask, z, -np.inf).argmax(), z.shape)
        inputs["route_geometry"] = dict(
            cat=xyz(m["cat"]),
            returns=[xyz(m["return_line"])],
            high_point=(*(t * (high[1] + 0.5, high[0] + 0.5)), z[high]),
        )
    return rules.evaluate(inputs, flags=dict(rules.ON, lidar_required=False), sustained_mask=steep, grid=t)


def verdict(r, m, z=None, t=None):
    check = west.evaluate_site(r, m)
    verdict = review(r, m, z, t)
    if check["steep_review"]:
        check["steep_review"] = bool(verdict.get("steep_penalty_points"))
        if not check["steep_review"]:
            check["status"] = "fails_on_lidar"
            check["misses"]["steep"] = west.rt.terrain.SUSTAINED_M - m["steep_max_run_m"]
        else:
            check["penalty_points"] = verdict["steep_penalty_points"]
    m["gates"] = verdict["gates"]
    failed = [k for k, g in m["gates"].items() if g["pass"] is False]
    gate = failed[0] if failed else None
    status = check["status"]
    tier = {
        "confirmed": "pass",
        "confirmed_with_steep_review": "steep_review",
        "weakened": "discretion",
        "fails_on_lidar": "fail",
    }[status]
    if failed == ["capacity"] and m["days"] >= us.CFG["capacity_target_days"] * us.CFG["near_capacity_ratio"]:
        tier = "near"
    return dict(tier=tier, binding_gate=gate, margin=check["misses"].get(gate), check=check)


def site(st, a, ids, props):
    uid = "FSE-" + str(a["cell"]) + "-" + bid(st, ids)
    out = W / "sites" / (uid + ".json")
    if out.exists():
        return read(out)
    guard()
    lots = [props[k] for k in ids]
    gs = [v[0] for v in lots]
    p = sh.union_all(gs)
    road = min(range(len(ids)), key=lambda i: lots[i][1])
    r = dict(
        snowrecon_id=uid,
        lots=list(ids),
        road_lot=ids[road],
        road_m=lots[road][1],
        floor_m=a["floor_m"],
        acres=p.area / 4046.8564224,
    )

    def finish(**kw):
        r.update(kw)
        save(out, r)
        return r

    def reject(gate, value, margin):
        return finish(tier="fail", binding_gate=gate, value=value, margin=margin)

    if r["road_m"] > us.CFG["road_limit_m"]:
        return reject("road", r["road_m"], us.CFG["road_limit_m"] - r["road_m"])
    geo = transform(ll, sh.set_precision(p, 0.0001))
    q = dict(r, geometry=sh.geometry.mapping(geo), lon=geo.centroid.x, lat=geo.centroid.y)
    z, t, poly, mask, inv = window(p, q)
    if not mask.any():
        return reject("pixels", 0, -1)
    hi = float(z[mask].max())
    lo = float(z[mask].min())
    vert = max(0, hi - max(lo, r["floor_m"]))
    r.update(vertical_m=vert, relief_m=hi - lo)
    if vert < us.screening_relief_m():
        return reject("floor", vert, vert - us.CFG["minimum_vertical_m"])
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    if not np.isfinite(slope[mask]).all():
        raise ValueError("missing slope")
    edges = west.rt.links(z, mask, poly, t)
    route = west.rt.descent(edges, z, slope, q["floor_m"])
    drop = float(z.flat[route[0]] - z.flat[route[-1]]) if route else 0.0
    r["return_m"] = drop
    if drop < us.CFG["minimum_return_m"] - us.CFG["discretion_margin_m"]:
        return reject("intermediate", drop, drop - us.CFG["minimum_return_m"])
    del edges
    m, _ = west.measure(q, z, t, False, W)
    assert m["return_m"] == drop
    v = verdict(q, m, z, t)
    r.update(v)
    if v["tier"] == "fail":
        return finish(gates=m["gates"])
    return finish(geometry=q["geometry"], lon=q["lon"], lat=q["lat"], metrics=m)


def route_cell(st, a, extended=False):
    path = W / st / str(a["cell"])
    suffix = ".expanded" if extended else ".run"
    if path.with_suffix(suffix).exists():
        return
    blocks = read(path.with_suffix(".blocks"))
    result = []
    for b in blocks:
        props = {}
        rows = []
        works = False
        for ids in active_groups(b):
            if len(ids) > 3 and works:
                break
            for k in ids:
                if k not in props:
                    p = sh.from_wkb(b["lots"][k]["shape"])
                    props[k] = p, distance(p)
            r = site(st, a, ids, props)
            rows.append(r["snowrecon_id"])
            if r["tier"] in ("pass", "steep_review"):
                check = W / (r["snowrecon_id"] + ".result")
                if not extended or (check.exists() and read(check)["tier"] in ("pass", "steep_review")):
                    works = True
        result.append(rows)
    save(path.with_suffix(suffix), result)
    print(st, a["cell"], sum(map(len, result)), flush=True)


def routes(i, n):
    for j, (st, a) in enumerate([(st, a) for st in SRC for a in cells(st)]):
        if j % n == i:
            route_cell(st, a)


def travel_inputs():
    d = W / "travel"
    d.mkdir(exist_ok=True)
    src = read(ROOT / "scripts/snowrecon_access_sources.json")

    def one(name):
        p = d / name
        if not p.exists():
            guard()
            r = requests.get(src[name]["url"], timeout=120)
            r.raise_for_status()
            if hashlib.sha256(r.content).hexdigest() != src[name]["sha256"]:
                raise ValueError(name + " digest")
            p.write_bytes(r.content)
        assert hashlib.sha256(p.read_bytes()).hexdigest() == src[name]["sha256"]
        print(name, "verified", flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, src))
    return d


LIMIT = 2**31


class Meter(west.Meter):
    def charge(self, n):
        guard()
        super().charge(n)


def catalog_rows(expanded=False):
    for st in SRC:
        for a in cells(st):
            path = W / st / str(a["cell"])
            suffix = ".expanded" if expanded and path.with_suffix(".expanded").exists() else ".run"
            for g in read(path.with_suffix(suffix)):
                for uid in g:
                    yield read(W / "sites" / (uid + ".json"))


def additional():
    base = {r["snowrecon_id"] for r in catalog_rows()}
    buckets = []
    for r in sorted(catalog_rows(True), key=lambda v: (len(v["lots"]), v["snowrecon_id"])):
        if r["snowrecon_id"] in base or r["tier"] not in ("pass", "steep_review"):
            continue
        code, p, _ = west.rt.project(r)
        for bucket in buckets:
            if (
                bucket[2][0]["snowrecon_id"].split("-")[1] != r["snowrecon_id"].split("-")[1]
                or bucket[0] != code
                or bucket[1].distance(p) > 1
            ):
                continue
            bounds = bucket[1].union(p.envelope).envelope
            if bounds.area > 85e6:
                continue
            bucket[1] = bounds
            bucket[2].append(r)
            break
        else:
            buckets.append([code, p.envelope, [r]])
    for _, _, items in buckets:
        yield items


def windows():
    sets = []
    for r in sorted(catalog_rows(), key=lambda v: (len(v["lots"]), v["snowrecon_id"])):
        if r["tier"] not in ("pass", "steep_review"):
            continue
        epsg, p, _ = west.rt.project(r)
        for code, area, items in sets:
            if epsg == code and area.distance(p) < 50 and area.union(p).envelope.area < 45e6:
                items.append(r)
                break
        else:
            sets.append([epsg, p, [r]])
    for _, _, items in sets:
        yield items


@patch.object(west.prior, "LIMIT", LIMIT)
def lidar(batch=windows):
    meter = Meter()
    log = W / "meter"
    if log.exists():
        vars(meter).update(read(log))
    meter.charge(0)

    def collect(items):
        first = items[0]
        uid = first["snowrecon_id"]
        path = W / (uid + ".source")
        if path.exists():
            return
        r = dict(
            first,
            geometry=sh.geometry.mapping(sh.union_all([sh.geometry.shape(v["geometry"]) for v in items])),
        )
        info = dict(layouts=[v["snowrecon_id"] for v in items], host="tnmaccess.nationalmap.gov")
        try:
            info["products"] = urls = west.prior.catalog(r, meter)
            if not urls:
                info["reason"] = "empty TNM index"
            else:
                info["host"] = "prd-tnm.s3.amazonaws.com"
                with west.prior.gateway(meter) as register:
                    grid = west.prior.surface(r, urls, register, info, buffer_m=24, private_only=True)
                if isinstance(grid, str):
                    info["reason"] = grid
                else:
                    z, t = grid
                    np.savez(W / (uid + ".npz"), z=z.astype("float32"), t=list(t)[:6])
        except west.prior.Budget:
            info["reason"] = "meter cap"
        except (OSError, RuntimeError, ValueError, requests.RequestException) as e:
            if "disk guard" in str(e):
                raise
            info["reason"] = type(e).__name__
        finally:
            with meter.lock:
                save(log, vars(meter))
        save(path, info)
        print(uid, len(items), info.get("reason", "ok"), meter.used, flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(collect, batch()))


def process(batch=windows, worker=0, total=1):
    proof = None
    for items in batch():
        uid = items[0]["snowrecon_id"]
        path = W / (uid + ".source")
        if not path.exists():
            continue
        info = read(path)
        assert info["layouts"] == [r["snowrecon_id"] for r in items]
        if "reason" in info:
            continue
        with np.load(W / (uid + ".npz")) as f:
            z = f["z"]
            t = Affine(*f["t"])
        assert hashlib.sha256(z.astype("<f4").tobytes()).hexdigest() == info["sha256"]
        for row in items[worker::total]:
            dest = W / (row["snowrecon_id"] + ".result")
            if dest.exists():
                proof = proof or read(dest)["proof"]
                continue
            guard()
            r = dict(
                row,
                state=row["snowrecon_id"].split("-")[2],
                area=row["lots"][0].split(":")[0] + ", " + row["snowrecon_id"].split("-")[2],
                parcel=" + ".join(k.split(":")[1] for k in row["lots"]),
                return_15_25_m=row["return_m"],
                steep_max_run_m=row["metrics"]["steep_max_run_m"],
            )
            epsg, p, inv = west.rt.project(r)
            assert info["epsg"] == epsg
            win = rio.windows.from_bounds(*p.buffer(10).bounds, t).round_offsets().round_lengths()
            grid = z[win.toslices()].astype(float)
            gridt = rio.windows.transform(win, t)
            if batch != windows:
                mask = geometry_mask([p], grid.shape, gridt, invert=True)
                slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, gridt.a))))
                edges = west.rt.links(grid, mask, p, gridt)
                line = west.rt.descent(edges, grid, slope, r["floor_m"])
                drop = float(grid.flat[line[0]] - grid.flat[line[-1]]) if line else 0.0
                del edges
                if drop < us.CFG["minimum_return_m"] - us.CFG["discretion_margin_m"]:
                    save(
                        dest,
                        dict(
                            proof=None,
                            tier="fail",
                            binding_gate="intermediate",
                            margin=drop - us.CFG["minimum_return_m"],
                            return_m=drop,
                        ),
                    )
                    continue
            m, replay = west.measure(r, grid, gridt, proof is None and batch == windows, W)
            proof = proof or replay
            check = verdict(r, m, grid, gridt)
            save(dest, dict(metrics=m, proof=replay, **check))
            print(row["snowrecon_id"], check["tier"], m["return_m"], check["margin"], flush=True)


BASE = "9a053727cced13abed79ac432c12f7ed492aa383"
RELATED = [
    "ad624a404b8121575d71dcb96397d2aa945ea652",
    "e55a005a17edd859c4065238b25c775d8ddf1066",
    "1b6d57b3348b994b00b1dac6a26fd9629d0bb5a4",
]


def known():
    lots = {k.split(":")[1] for r in catalog_rows(True) for k in r["lots"]}
    hits = defaultdict(list)

    def scan(name, blob):
        for x in set(re.findall(rb"[A-Za-z0-9]{8,}", blob)):
            if x.decode() in lots:
                hits[x.decode()].append(name)

    for f in sorted((ROOT / "docs").glob("snowrecon*/**/*.json")):
        if OUT not in f.parents and "masks" not in f.parts:
            scan(str(f.relative_to(ROOT)), f.read_bytes())
    for f in sorted((ROOT / "docs").glob("snowrecon*.json")):
        scan(str(f.relative_to(ROOT)), f.read_bytes())
    for f in sorted((ROOT / "data").glob("snowrecon_us_lidar*.json")):
        scan(str(f.relative_to(ROOT)), f.read_bytes())
    for commit in RELATED:
        for f in [
            "data/snowrecon_us_lidar_claims.json",
            *(
                ["docs/snowrecon_us/owner-blocks/west/" + s + "/layouts.json" for s in SRC]
                if commit == RELATED[0]
                else [
                    "data/snowrecon_us_lidar_"
                    + ("id_north" if commit == RELATED[1] else "id_south_nv")
                    + ".json"
                ]
            ),
        ]:
            scan(commit + ":" + f, subprocess.check_output(["git", "show", commit + ":" + f], cwd=ROOT))
    save(W / "known", hits)
    print(len(lots), len(hits))


def benchmark():
    data = read(ob.OUT)
    geometries = {
        k: transform(mt.project, sh.geometry.shape(g)) for k, g in data["benchmark_parcels"].items()
    }
    graph = ob.edges(geometries)
    seed = ob.SWEET_IDS[0]
    names = {k: next(i + 1 for i, b in enumerate(data["blocks"]) if k in b) for k in graph}
    block = ob.component(seed, graph, names)
    choice = ob.extensions(
        {seed}, graph, data["blocks"], {k: v["order_10m"] for k, v in data["lots"].items()}
    )["high_corner"]["parcels"]
    assert set(choice) == set(ob.SWEET_IDS[:3]) <= block
    assert tuple(sorted(choice)) in set(ob.groups(graph, {seed}))
    return choice


@patch.object(west.prior, "LIMIT", LIMIT)
def retry_gaps():
    """Keep holes in partial COG windows. Test each clipped footprint separately."""
    meter = Meter()
    log = W / "meter"
    vars(meter).update(read(log))
    for path in sorted(W.glob("*.source")):
        d = read(path)
        if d.get("reason") != "incomplete coverage" or "retry" in d:
            continue
        x, y, X, Y = d["bounds"]
        t = Affine(3, 0, x, 0, -3, Y)
        grid = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
        try:
            with west.prior.gateway(meter) as register:
                for tile in d["tiles"]:
                    assert tile["cog"]
                    with rio.open(register(tile["url"])) as src:
                        assert src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG" and all(
                            abs(z - 1) <= 0.01 for z in src.res
                        )
                        w = src.window(*tile["bounds"]).round_lengths()
                        raw = src.read(1, window=w, masked=True).filled(np.nan)
                        tmp = np.full_like(grid, np.nan)
                        reproject(
                            raw,
                            tmp,
                            src_transform=src.window_transform(w),
                            src_crs=src.crs,
                            dst_crs=d["epsg"],
                            dst_transform=t,
                            src_nodata=np.nan,
                            dst_nodata=np.nan,
                            resampling=Resampling.bilinear,
                        )
                        np.copyto(grid, tmp, where=np.isnan(grid))
            checked = {}
            for uid in d["layouts"]:
                r = read(W / "sites" / (uid + ".json"))
                epsg, p, _ = west.rt.project(r)
                assert epsg == d["epsg"]
                win = rio.windows.from_bounds(*p.buffer(10).bounds, t).round_offsets().round_lengths()
                z = grid[win.toslices()].astype(float)
                local = rio.windows.transform(win, t)
                needed = geometry_mask([p.buffer(5)], z.shape, local, invert=True)
                checked[uid] = int((needed & ~np.isfinite(z)).sum())
                if checked[uid] == 0:
                    m, _ = west.measure(r, z, local, False, W)
                    save(W / (uid + ".result"), dict(metrics=m, proof=None, **verdict(r, m, z, local)))
            d["retry"] = dict(missing_cells=checked, sha256=hashlib.sha256(grid.tobytes()).hexdigest())
        except (west.prior.Budget, requests.RequestException, OSError) as e:
            d["retry"] = dict(reason=type(e).__name__)
        finally:
            save(log, vars(meter))
        save(path, d)
        print(path.stem, meter.used, flush=True)


RANK = ["pass", "steep_review", "discretion", "pending_lidar", "near", "fail"]


def rank(r):
    return (RANK.index(r["tier"]), len(r["lots"]), -r.get("return_m", 0), r["snowrecon_id"])


def valid_id(x):
    return bool(re.search(r"[0-9]{4}", x) and re.fullmatch(r"[0-9A-Za-z. -]+", x))


def compact(r):
    row = {k: v for k, v in r.items() if k not in ("shape", "geometry", "metrics")}
    if row.get("pid") and not valid_id(row["pid"]):
        row.update(pid=None, identifier_status="non-parcel label withheld")
    if "neighbors" in row:
        safe = [k for k in r["neighbors"] if valid_id(k.split(":")[1])]
        row.update(neighbors=safe, unidentified_neighbors=len(r["neighbors"]) - len(safe))
    return row


def resolve(uid, b, refs, prior):
    r = read(W / "sites" / (uid + ".json"))
    row = dict(
        compact(r),
        relief_10m=r.get("relief_m"),
        tier_10m=r["tier"],
        return_10m=r.get("return_m"),
        lidar_class="not checked (10 m only)",
        block_id=b["block_id"],
    )
    m = r.get("metrics")
    check = r.get("check", {})
    if uid in refs:
        source, d = refs[uid]
        row["window"] = source
        result = W / (uid + ".result")
        if result.exists():
            v = read(result)
            m = v.get("metrics")
            check = v.get("check", {})
            row.update(
                tier=v["tier"],
                binding_gate=v["binding_gate"],
                margin=v["margin"],
                lidar_class=check.get("status", "fails_on_lidar"),
                check=check,
            )
            if m is None:
                row.update(return_m=v["return_m"], value=v["return_m"], check=dict(status="fails_on_lidar"))
            if v.get("proof"):
                row["regression"] = dict(v["proof"], metrics={k: m[k] for k in v["proof"]["fields"]})
        elif d.get("reason") == "empty TNM index":
            row.update(lidar_class="no_lidar")
        else:
            assert d.get("reason"), uid
            row.update(
                tier="pending_lidar",
                check=dict(status="pending_lidar"),
                lidar_class="pending_lidar",
                reason=d["reason"],
                missing_cells=d.get("retry", {}).get("missing_cells", {}).get(uid),
            )
    else:
        assert r["tier"] not in ("pass", "steep_review")
    overlap = {k: prior[k.split(":")[1]] for k in r["lots"] if k.split(":")[1] in prior}
    row.update(
        known_lots=overlap,
        outcome=(
            "known_site_variant" if overlap else "new_site_pass" if row["tier"] == "pass" else row["tier"]
        ),
    )
    if m:
        row.update(
            relief_m=m["relief_m"],
            vertical_m=m["vert_above_floor_m"],
            return_m=m["return_m"],
            days=m["days"],
            gates=m["gates"],
            cat_hits=m["cat_steep_cells"],
            return_hits=m["return_steep_cells"],
        )
        for role, line in [("upper_lot", m["cat"]), ("return_lot", m["return_line"])]:
            if line:
                point = sh.Point(*xy(*line["polyline"][-1]))
                row[role] = min(r["lots"], key=lambda k: point.distance(sh.from_wkb(b["lots"][k]["shape"])))
    if row["tier"] != "fail":
        assert m and m["cat"] and m["return_line"]
        row["shortfall"] = check.get("shortfall")
    return row


def card(st, row, b):
    uid = row["snowrecon_id"]
    r = read(W / "sites" / (uid + ".json"))
    v = W / (uid + ".result")
    m = read(v)["metrics"] if v.exists() else r["metrics"]
    parts = [b["lots"][k] for k in r["lots"]]
    return dict(
        row,
        area=", ".join(sorted(set(p["county"].title() for p in parts))) + ", " + st.upper(),
        parcel=" + ".join(p["pid"] for p in parts),
        geometry=r["geometry"],
        lat=r["lat"],
        lon=r["lon"],
        m2=r["acres"] * 4046.8564224,
        parcel_shapes=[sh.geometry.mapping(transform(ll, sh.from_wkb(p["shape"]))) for p in parts],
        strips=[dict(parcel=p["pid"], **p["overlap"]) for p in parts if p.get("overlap")],
        same_owner=all(p.get("basis", "same_owner") == "same_owner" for p in parts),
        cat_line=m["cat"]["polyline"],
        descent=m["return_line"]["polyline"],
        steep_max_run_m=m["steep_max_run_m"],
        road_status=m["private_road"]["status"],
        tracked=bool(m["tracked"]),
        passed=row["tier"] == "pass",
    )


def stats(entries):
    sites = [r for e in entries for r in e["layouts"]]
    records = [r for e in entries for r in e["parcels"]]
    blocks = [b for e in entries for b in e["blocks"]]
    return dict(
        boundary_m=sum(e["boundary_m"] for e in entries),
        parcels_returned=len(records),
        count_batches=sum(len(e["counts"]) for e in entries),
        parity=all(e["parity"] for e in entries),
        high_corners=sum(r["outcome"] == "high_corner" for r in records),
        parcel_outcomes=Counter(r["outcome"] for r in records),
        overlap_strips=sum(r.get("overlap", {}).get("status") == "strip" for r in records),
        blocks=[
            dict(block_id=b["block_id"], acres=b["acres"], outcome=b["outcome"]) for b in blocks if b["lots"]
        ],
        unresolved_roots=Counter(b["outcome"] for b in blocks if not b["lots"]),
        block_outcomes=Counter(b["outcome"] for b in blocks if b["lots"]),
        sites_by_lot_count=Counter(len(r["lots"]) for r in sites),
        tiers_10m=Counter(r["tier_10m"] for r in sites),
        lidar_classes=Counter(r["lidar_class"] for r in sites),
        final_tiers=Counter(r["tier"] for r in sites),
        outcomes=Counter(r["outcome"] for r in sites),
        known_site_variants=sum(bool(r["known_lots"]) for r in sites),
        new_sites=[r["snowrecon_id"] for r in sites if r.get("representative")],
    )


def assemble(st, refs, prior):
    entries = []
    proposals = []
    for a in cells(st):
        path = W / st / str(a["cell"])
        counts = read(path.with_suffix(".counts"))
        parcels = [compact(r) for r in read(path.with_suffix(".high"))]
        raw = read(path.with_suffix(".blocks"))
        assert all(valid_id(k.split(":")[1]) for b in raw for k in b.get("lots", {}))
        routed = read(path.with_suffix(".expanded" if path.with_suffix(".expanded").exists() else ".run"))
        assert len(raw) == len(routed)
        entry = dict(
            fit=a,
            boundary_m=sh.from_wkb(path.with_suffix(".wkb").read_bytes()).length,
            counts=[r["count"] for r in counts],
            parity=all(r["count"] == len(set(r["ids"])) for r in counts)
            and len(parcels) == len({v for r in counts for v in r["ids"]}),
            parcels=parcels,
            blocks=[],
            layouts=[],
        )
        assert entry["parity"]
        boundary = box(a)
        for b, ids in zip(raw, routed):
            members = b.get("lots", {})
            b["block_id"] = bid(st, members or b["roots"])
            rows = [resolve(i, b, refs, prior) for i in ids]
            entry["layouts"].extend(rows)
            eligible = [v for v in rows if not v["known_lots"] and v["tier"] != "fail"]
            if eligible:
                proposals.extend((v, b) for v in eligible)
            if members:
                # Expand beyond the cell without clipping private lots at an artificial border.
                private = sh.union_all([sh.from_wkb(v["shape"]) for v in members.values() if "shape" in v])
                b["acres"] = private.area / 4046.8564224
                b["outside_cell_acres"] = private.difference(boundary).area / 4046.8564224
                b["truncated_acres"] = 0
            else:
                b["acres"] = None
            b["outcome"] = (
                min(eligible or rows, key=rank)["outcome"] if rows else b.get("reason", "no_private_layout")
            )
            entry["blocks"].append(dict(b, lots={k: compact(v) for k, v in members.items()}))
        entries.append(entry)
    # Collapse overlapping options transitively. Each variant retains its own measurements.
    groups = []
    for v, b in proposals:
        lots = set(v["lots"])
        items = [(v, b)]
        for g in groups.copy():
            if lots & g[0]:
                groups.remove(g)
                lots.update(g[0])
                items += g[1]
        groups.append((lots, items))
    cards = []
    for _, items in groups:
        row, b = min(items, key=lambda pair: rank(pair[0]))
        row["representative"] = True
        for v, _ in items:
            v["site_reference"] = row["snowrecon_id"]
        cards.append(card(st, row, b))
    save(OUT / (st + ".json"), dict(rows=sorted(cards, key=rank)))
    payload = json.dumps(entries, separators=(",", ":"), allow_nan=False).encode()
    (OUT / (st + ".ledger.json.gz")).write_bytes(gzip.compress(payload, mtime=0))
    return cards, dict(totals=stats(entries), cells={e["fit"]["cell"]: stats([e]) for e in entries})


def publish():
    guard()
    refs = {}
    sources = {}
    for f in sorted(W.glob("*.source")):
        d = read(f)
        sources[f.stem] = d
        for uid in d["layouts"]:
            assert uid not in refs
            refs[uid] = f.stem, d
    prior = read(W / "known")
    cards = []
    states = {}
    for st in SRC:
        rows, states[st] = assemble(st, refs, prior)
        cards += rows
    meter = read(W / "meter")
    assert meter["used"] <= LIMIT
    save(
        OUT / "report.json",
        dict(
            states=states,
            basis={s: basis(s) for s in SRC},
            benchmark=benchmark(),
            related=RELATED,
            base=BASE,
            sources=sources,
            parcel_services={s: v[1] for s, v in SRC.items()},
            disk=dict(start=read(W / "start"), end=guard()),
            lidar=dict(meter, limit=LIMIT),
        ),
    )
    save(
        OUT / "plan.json",
        dict(
            remaining_cells=[],
            retry=[
                dict(
                    source=k,
                    reason=d["reason"],
                    host=d["host"],
                    layouts=[i for i in d["layouts"] if not (W / (i + ".result")).exists()],
                )
                for k, d in sources.items()
                if d.get("reason") not in (None, "empty TNM index")
            ],
        ),
    )
    save(
        OUT / "handoff_dd.json",
        dict(
            sites=[
                dict(
                    id=v["snowrecon_id"],
                    lots=v["lots"],
                    owner_type="unknown",
                    land_swap="unknown",
                    deed_limits="unknown",
                    easement_map="unknown",
                    winter_road="unknown",
                    sale_status="unknown",
                )
                for v in cards
                if v["tier"] in ("pass", "steep_review")
            ]
        ),
    )
    for r in cards:
        print(r["snowrecon_id"], r["tier"], r["parcel"], r["return_m"], r["lat"], r["lon"], flush=True)
    data = travel.build(
        travel_inputs(),
        [("fs-edge", [(v["snowrecon_id"], v["lat"], v["lon"], v["geometry"]) for v in cards])],
    )
    save(OUT / "access.json", data)


def run():
    W.mkdir(exist_ok=True, parents=True)
    if not (W / "start").exists():
        save(W / "start", guard())
    for st in SRC:
        prep(st)
    for f in (inventory, classes, screen):
        jobs(f)
    ground()
    mosaics.cache_clear()
    heights()
    build()
    ground()
    mosaics.cache_clear()
    routes(0, 1)
    lidar()
    process()
    for st in SRC:
        for a in cells(st):
            path = W / st / (str(a["cell"]) + ".run")
            if any(
                read(W / "sites" / (uid + ".json"))["tier"] in ("pass", "steep_review")
                for group in read(path)
                for uid in group
            ):
                route_cell(st, a, True)
    lidar(additional)
    process(additional)
    retry_gaps()
    known()
    publish()


if __name__ == "__main__":
    try:
        run()
    except RuntimeError as exc:
        if "disk guard" in str(exc) or "disk guard" in str(exc.__cause__):
            save(
                W / "plan.json",
                dict(
                    reason="disk guard",
                    remaining_cells=[
                        (s, a["cell"])
                        for s in SRC
                        for a in cells(s)
                        if not (W / s / (str(a["cell"]) + ".run")).exists()
                    ],
                ),
            )
        raise
