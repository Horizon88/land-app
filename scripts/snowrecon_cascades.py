"""Return-first screening. Separate the 159 Baker comparisons from Cascades acquisitions."""

from pathlib import Path
from unittest.mock import patch
from collections import Counter, defaultdict
import csv, os, json, math
import numpy as np
from pyproj import Transformer
import snowrecon_eor_edges as old
from snowrecon_eor_edges import ROOT, CACHE, mask, sh, transform, fs, nw, read, save
from snowrecon_rank59 import fit

W = Path(os.getenv("CASCADES_WORK", "/tmp/sr71"))
OUT = ROOT / "data/snowrecon_us_cascades"
NAMES = "Deschutes Jefferson Linn Lane Douglas Klamath Jackson Hood_River Wasco Clackamas Marion Skamania Klickitat Yakima Lewis Pierce King Kittitas Chelan Okanogan Snohomish Skagit Whatcom".split()
NAMES = [x.replace("_", " ") for x in NAMES]
project = Transformer.from_crs(4326, 32610, always_xy=True).transform
inverse = Transformer.from_crs(32610, 4326, always_xy=True).transform


def codes():
    import fiona

    with fiona.open("zip://" + str(CACHE / "us/tl_2025_us_county.zip")) as src:
        ids = {
            r["properties"]["NAME"]: r["properties"]["GEOID"]
            for r in src
            if r["properties"]["STATEFP"] in ("41", "53")
            and r["properties"]["NAME"] in NAMES
            and (r["properties"]["STATEFP"] == "41") == (NAMES.index(r["properties"]["NAME"]) < 11)
        }
    return {ids[n]: n for n in NAMES}


def grid():
    OUT.mkdir(exist_ok=True, parents=True)
    with patch.multiple(mask, COUNTIES=list(codes()), project=project, inverse=inverse, OUT=OUT):
        mask.build()
    s = read(OUT / "stations.json")
    s.update(crs="EPSG:32610", counties=codes())
    save(OUT / "stations.json", s)


def recheck_inputs():
    w = W / "eor"
    w.mkdir(exist_ok=True, parents=True)
    nw.W = old.W = w
    prior = read(old.OUT / "blocks.json")
    ids = sorted(
        {
            k
            for key, r in prior["layouts"].items()
            if r["status"] == "boundary_review"
            for k in key.split("+")
        }
    )
    url = old.SRC["Baker"][0]
    meta = nw.fetch(w, url, dict(f="json"))
    save(w / "fields", [x["name"] for x in meta["fields"]])
    geo = {
        a["MapTaxlot"]: transform(old.project, g)
        for a, g in nw.query(
            w, url, "MapTaxlot", where="MapTaxlot IN (" + ",".join(map(repr, ids)) + ")"
        )
    }
    assert set(geo) == set(ids)
    save(w / "fullgeom", {k: p.wkb_hex for k, p in geo.items()})
    old.federal()
    with patch.object(old, "grid_lots", lambda: {}):
        old.tiles([sh.union_all(list(geo.values()))])


def tile_window(p, inv, w):
    ll = transform(inv, p)

    def surface(_):
        bounds = transform(inv, p.envelope.buffer(55)).bounds
        files = [w / (tile + ".tif") for tile in fs.terrain_files(sh.box(*bounds))]
        a, t = fs.merge(files, bounds=bounds, nodata=np.nan, masked=True)
        return a[0].filled(np.nan), t

    with patch.object(fs, "elevation", surface):
        return fs.window(p, dict(geometry=sh.geometry.mapping(ll), lon=ll.centroid.x, lat=ll.centroid.y))


def proxy(p, inv, w):
    q = transform(inv, p).centroid
    f = fit(q.y, q.x)
    row = dict(fit=f, status="no_R0_floor")
    if not mask.qualifies(f):
        return row
    z, t, poly, m, _ = tile_window(p, inv, w)
    if not m.any():
        return dict(row, status="no_cell")
    floor = f["floor_m"]
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    above = m & (z >= floor)
    line = []
    if above.any():
        edges = fs.west.rt.links(z, above, poly, t)
        line = fs.west.rt.descent(edges, z, slope, floor)
    hi = float(z[m].max())
    lo = float(z[m].min())
    vert = max(0, hi - max(lo, floor))
    drop = float(z.flat[line[0]] - z.flat[line[-1]]) if len(line) else None
    return dict(
        row,
        vertical_m=vert,
        proxy_m=drop,
        end_m=float(z.flat[line[-1]]) if len(line) else None,
        status="screen_only",
    )


def depth(p, public):
    v = fs.ob.overlap(p, p.intersection(public))
    return dict(area_m2=v["area_m2"], depth_m=v["max_depth_m"]) if v else dict(area_m2=0, depth_m=0)


def recheck():
    w = W / "eor"
    old.W = w
    geo = {k: sh.from_wkb(v) for k, v in read(w / "fullgeom").items()}
    if not (w / "fee").exists():
        with patch.object(old, "masks", lambda: {"41001": sh.union_all(list(geo.values())).envelope}):
            old.prep()
    pad = sh.union_all(
        [
            sh.from_wkb(g)
            for _, g in read(w / "fee")
            if sh.from_wkb(g).intersects(sh.union_all(list(geo.values())).envelope)
        ]
    )
    sma = sh.union_all(
        [transform(old.project, sh.geometry.shape(r["geometry"])) for r in read(w / "corners/sma")]
    )
    lots = {
        k: dict(pad=depth(p, pad), sma=depth(p, sma), county="unknown (taxlot geometry only)")
        for k, p in geo.items()
    }
    bad = {k for k, r in lots.items() if max(r["pad"]["depth_m"], r["sma"]["depth_m"]) > 5}
    print(bad)
    parents = {}
    rows = {}
    footprints = {}
    for key, r in read(old.OUT / "blocks.json")["layouts"].items():
        if r["status"] != "boundary_review":
            continue
        parents[key] = {}
        for how in ["drop", "trim"]:
            kept = {
                k: geo[k] if k not in bad else geo[k].difference(pad.union(sma))
                for k in key.split("+")
                if how == "trim" or k not in bad
            }
            ids = []
            for part in sh.get_parts(sh.union_all(list(kept.values()))):
                if not part.area:
                    continue
                group = sorted(k for k, g in kept.items() if part.intersection(g).area > 1e-6)
                label = (
                    ("trim:" if bad.intersection(group) else "")
                    + "+".join(group)
                    + ":"
                    + old.hashlib.sha256(sh.normalize(part).wkb).hexdigest()[:12]
                )
                if label not in rows:
                    rows[label] = dict(
                        proxy(part, old.inverse, w),
                        lots=group,
                        area_m2=part.area,
                        ownership="ownership_unknown",
                        requires_survey=bool(bad.intersection(group)),
                    )
                footprints[label] = transform(old.inverse, part)
                ids.append(label)
            parents[key][how] = ids or ["empty after removal"]
    print(
        len(parents),
        len(rows),
        Counter(x["status"] for x in rows.values()),
        max((x.get("vertical_m", 0) for x in rows.values()), default=None),
    )
    from snowrecon_rank61 import travel

    for k, v in travel(footprints).items():
        rows[k]["getting_there_km"] = v
        if rows[k].get("proxy_m") is None and rows[k]["status"] == "screen_only":
            rows[k]["status"] = "no_connected_return"
    save(
        OUT / "recheck.json",
        dict(
            lots=lots,
            parents=parents,
            remainders=rows,
            closure=dict(vertical_misses=167, separations=86),
            meter=[nw.logs(w), nw.logs(w / "corners")],
        ),
    )


DEM = CACHE / "us/dem"


def areas():
    return {
        r["properties"]["county"]: transform(project, sh.geometry.shape(r["geometry"]))
        for r in read(OUT / "mask.geojson")["features"]
    }


def fees(st):
    path = W / st
    if not path.exists():
        meta, _, wk, a = old.ogr(
            f"/vsizip/{CACHE}/us/wa-west/{st}.zip/PADUS4_0_State{st}.gdb",
            layer="PADUS4_0Fee_State_" + st,
            columns=["Own_Type", "Mang_Name"],
        )
        col = dict(zip(meta["fields"], a))
        ii = col["Own_Type"] != "PVT"
        fwd = Transformer.from_crs(5070, 32610, always_xy=True).transform
        geo = sh.make_valid(sh.transform(sh.from_wkb(wk[ii]), lambda xy: np.column_stack(fwd(*xy.T))))
        save(path, [(str(k), g.wkb_hex) for k, g in zip(col["Mang_Name"][ii], geo)])
    rows = read(path)
    return tuple(
        sh.STRtree([sh.from_wkb(g) for k, g in rows if not edge or k in ("BLM", "USFS")])
        for edge in [False, True]
    )


def points(fill=False):
    nw.W = W
    import rasterio

    regions = areas()
    floors = {
        (int(x["easting"]), int(x["northing"])): float(x["floor_m"])
        for x in csv.DictReader((OUT / "nodes.csv").open())
        if x["floor_m"] and int(x["n"]) >= 6 and float(x["r2"] or 0) >= 0.4
    }
    for st in ["OR", "WA"]:
        if fill and st == "OR":
            continue
        _, tree = fees(st)
        for code, p in regions.items():
            if code.startswith("41") != (st == "OR"):
                continue
            path = W / (code + ".points")
            if path.exists() and (not fill or not read(path)["missing"]):
                continue
            g = tree.geometries[tree.query(p, predicate="intersects")]
            edge = sh.union_all(sh.intersection(g, p.buffer(50))).boundary.intersection(p)
            xy = sh.get_coordinates(sh.segmentize(edge, 60))
            lon, lat = inverse(*xy.T)
            cells = np.rint(xy / 2000).astype(int) * 2000
            best = {}
            missing = Counter()
            tiles = defaultdict(list)
            for j, (a, b) in enumerate(zip(lon, lat)):
                tiles[f"n{math.ceil(b)}w{math.ceil(-a)}"].append(j)
            for name, idx in tiles.items():
                tile = DEM / f"USGS_13_{name}.tif"
                if not tile.exists():
                    if not fill:
                        missing[name] = len(idx)
                        continue
                    w = W / "sparse"
                    w.mkdir(exist_ok=True)
                    if not (w / "log").exists():
                        save(w / "log", dict(bytes=0, before=nw.guard(), after=nw.guard()))
                    with patch.multiple(old, W=w, inverse=inverse, grid_lots=lambda: {}):
                        old.tiles([sh.Point(*xy[j]) for j in idx])
                    tile = w / (name + ".tif")
                with rasterio.open(tile) as ds:
                    r, c = rasterio.transform.rowcol(ds.transform, lon[idx], lat[idx])
                    z = (
                        ds.read(1)[r, c]
                        if tile.parent == DEM
                        else [a[0] for a in ds.sample(zip(lon[idx], lat[idx]))]
                    )
                for j, h in zip(idx, z):
                    key = tuple(cells[j])
                    if key in floors and (key not in best or h > best[key][0]):
                        best[key] = (float(h), *xy[j])
            rows = sorted([[h - floors[k], x, y] for k, (h, x, y) in best.items()], reverse=True)
            print(code, len(rows), rows[:1], missing, flush=True)
            if fill:
                previous = read(path)["rows"]
                extra = [r for r in rows if r not in previous and r[0] >= 140]
                rows = previous + extra
            save(path, dict(rows=rows, missing=missing))


def collect(only=None):
    from snowrecon_pnw_sweep import SOURCES
    from snowrecon_or_gaps import DOUGLAS_URL
    import re

    nw.W = W
    for code, name in codes().items():
        if only and only != code:
            continue
        pts = W / (code + ".points")
        if not pts.exists():
            continue
        url, field = (
            (DOUGLAS_URL, "TAXID")
            if name == "Douglas"
            else SOURCES["WA" if code.startswith("53") else name]
        )
        field = "TLNO" if name == "Clackamas" else field
        for i, (h, x, y) in enumerate(read(pts)["rows"]):
            if i >= 5 and h < 140:
                continue
            path = W / f"{code}.{i}.lots"
            if path.exists():
                if read(path).get("stop"):
                    break
                continue
            bounds = transform(inverse, sh.box(x - 1100, y - 1100, x + 1100, y + 1100)).bounds
            rows = []
            rec = dict(url=url, bounds=bounds, rows=rows)
            try:
                for a, g in nw.query(W, url, field, bounds=bounds):
                    pid = a.get("ORIG_PARCEL_ID" if code.startswith("53") else field)
                    if code.startswith("53") and str(a.get("COUNTY_NM")).zfill(3) not in (
                        code[2:],
                        name,
                    ):
                        continue
                    k = str(pid or "").strip()
                    rows.append(
                        [k if re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", k) else None, g.wkb_hex]
                    )
            except Exception as exc:
                msg = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                rec.update(pending_retry=msg, stop=msg != "transfer limit")
            save(path, rec)
            print(code, i, len(rows), rec.get("pending_retry"), flush=True)
            if rec.get("stop"):
                break


def citations():
    d = ROOT / "docs/snowrecon_us"
    hits = defaultdict(set)
    for tab in (
        "east-or",
        "pnw-sweep",
        "or-gaps",
        "pnw-assemblies",
        "pnw-recovery",
        "orwa-assemblies-2",
        "orwa-assemblies-3",
        "south-cascades",
        "warners-east-cascades",
        "wa-west",
    ):
        for r in read(d / tab / "index.json")["rows"]:
            for k in str(r.get("parcel", "")).split("+"):
                hits[r.get("county"), k.strip()].add(tab)
    for st in ["wa-north", "wa-south", "or"]:
        for r in json.load(old.gzip.open(d / f"fs-edge/{st}.ledger.json.gz")):
            for a in r["parcels"]:
                hits[a["county"], a["pid"]].add("fs-edge/" + st)
    for st in ["wa", "or"]:
        for r in json.load(old.gzip.open(d / f"owner-blocks/west/{st}/ledger.json.gz"))["clusters"]:
            for k in r["lots"]:
                hits[r["county"], k].add("owner-blocks/" + st)
    for group in read(ROOT / "data/snowrecon_us_lidar_claims.json"):
        for k in group.split("+"):
            hits[None, k].add("claims")
    return hits


def local(tree, p):
    return sh.union_all(tree.geometries[tree.query(p, predicate="intersects")])


def screen(st):
    prior = citations()
    regions = areas()
    pad, edge = fees(st)
    for code, name in codes().items():
        if code.startswith("41") != (st == "OR"):
            continue
        files = sorted(W.glob(code + ".*.lots"))
        if not files:
            continue
        path = W / (code + ".screen")
        if path.exists() and path.stat().st_mtime > max(x.stat().st_mtime for x in files):
            continue
        groups = defaultdict(set)
        rows = {}
        polys = {}
        for file in files:
            for k, g in read(file)["rows"]:
                if k:
                    groups[k].add(g)
        for k, parts in groups.items():
            row = rows[k] = {}
            cites = prior[name, k] | prior[None, k]
            if cites:
                row.update(status="cited", sources=sorted(cites))
                continue
            p = sh.union_all([transform(project, sh.from_wkb(x)) for x in parts])
            g = p.intersection(regions[code])
            row.update(area_m2=p.area, in_mask_m2=g.area)
            if not g.area:
                row.update(status="outside_mask")
                continue
            gap = g.distance(edge.geometries[edge.nearest(g)])
            row.update(gap_m=gap)
            if gap > 5:
                row.update(status="away_from_edge")
                continue
            public = local(pad, p)
            v = depth(p, public)
            row.update(pad=v)
            if v["depth_m"] > 5:
                row.update(
                    status=(
                        "public_dominated"
                        if p.area > 2e7 and v["area_m2"] / p.area > 0.9
                        else "boundary_review"
                    )
                )
                continue
            clean = g.difference(public)
            if not clean.area:
                row.update(status="no_private_area")
                continue
            polys[k] = clean.wkb_hex
            row.update(status="candidate", ownership="ownership_unknown")
        save(path, dict(rows=rows, geo=polys))
        print(code, Counter(x["status"] for x in rows.values()), flush=True)


def candidates():
    return {
        file.stem + "-" + k: sh.from_wkb(g)
        for file in sorted(W.glob("*.screen"))
        for k, g in read(file)["geo"].items()
    }


def acquire():
    assert len(areas()) == 23
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(collect, codes()))


def layouts():
    import itertools

    geo = {}
    checks = {}
    for k, p in candidates().items():
        path = W / "blm" / ("full-" + k)
        a = read(path) if path.exists() else {"pending_retry": "SMA unavailable"}
        g = sh.from_wkb(a.pop("remaining")) if "remaining" in a else p
        checks[k] = a
        if a.get("depth_m", 0) <= 5 and g.area:
            geo[k] = g
    sets = {tuple([k]) for k in geo}
    for j in [2, 3]:
        for group in list(sets):
            if len(group) == j - 1:
                for k in geo:
                    if k not in group and any(geo[k].intersects(geo[i]) for i in group):
                        sets.add(tuple(sorted((*group, k))))
    return checks, {"+".join(group): sh.union_all([geo[k] for k in group]) for group in sorted(sets)}


def triage():
    checks, groups = layouts()
    w = W / "terrain"
    w.mkdir(exist_ok=True)
    nw.W = w
    if not (w / "log").exists():
        save(w / "log", dict(bytes=0, before=nw.guard(), after=nw.guard()))
    extras = []
    for p in groups.values():
        for tile in fs.terrain_files(transform(inverse, p.envelope.buffer(60))):
            a = DEM / f"USGS_13_{tile}.tif"
            b = w / (tile + ".tif")
            if a.exists():
                if not b.exists():
                    b.symlink_to(a)
            else:
                extras.append(p)
    if extras:
        # Never write to the shared DEMs, including seams.
        terrain = fs.terrain_files
        with patch.multiple(old, W=w, inverse=inverse, grid_lots=lambda: {}), patch.object(
            fs, "terrain_files", lambda p: [k for k in terrain(p) if not (w / (k + ".tif")).is_symlink()]
        ):
            old.tiles(extras)
    rows = {}
    for k, g in groups.items():
        try:
            row = proxy(g, inverse, w)
        except ValueError as exc:
            if str(exc) != "incomplete layout":
                raise
            point = transform(inverse, g).centroid
            row = dict(status="incomplete 3DEP coverage", fit=fit(point.y, point.x))
            print(k, row, flush=True)
        if row.get("proxy_m") is None and row["status"] == "screen_only":
            row["status"] = "no_connected_return"
        rows[k] = row
    print(
        len(rows),
        Counter(x["status"] for x in rows.values()),
        max((r.get("proxy_m") or 0 for r in rows.values()), default=None),
    )
    save(W / "results", dict(checks=checks, rows=rows))


def full_lots():
    groups = defaultdict(set)
    keys = candidates()
    for path in sorted(W.glob("*.lots")):
        for pid, g in read(path)["rows"]:
            k = path.name[:5] + "-" + str(pid)
            if k in keys:
                groups[k].add(g)
    return {k: sh.union_all([transform(project, sh.from_wkb(x)) for x in v]) for k, v in groups.items()}


def source_groups():
    from snowrecon_rank61 import h

    w = W / "blm"
    w.mkdir(exist_ok=True)
    nw.W = w
    clean = candidates()
    for key, p in full_lots().items():
        file = w / ("full-" + key)
        if file.exists():
            continue
        box = transform(inverse, p).envelope.buffer(0.0002)
        url = h.SMA + "/query"
        try:
            rec = nw.fetch(
                w,
                url,
                dict(
                    f="json",
                    where="1=1",
                    geometry=",".join(map(str, box.bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    returnGeometry="false",
                    outFields="OBJECTID,ADMIN_AGENCY_CODE",
                ),
            )
            assert not rec.get("exceededTransferLimit")
            parts = []
            for a in rec["features"]:
                attr = a["attributes"]
                if attr["ADMIN_AGENCY_CODE"] == "PVT":
                    continue
                oid = str(attr["OBJECTID"])
                cache = w / oid
                if not cache.exists():
                    data = nw.fetch(
                        w,
                        url,
                        dict(
                            f="geojson",
                            returnZ="false",
                            returnM="false",
                            where="OBJECTID=" + oid,
                            outFields="ADMIN_AGENCY_CODE",
                            outSR=4326,
                        ),
                        120000000,
                    )
                    assert len(data["features"]) == 1
                    cache.write_bytes(sh.geometry.shape(data["features"][0]["geometry"]).wkb)
                part = sh.make_valid(sh.clip_by_rect(sh.from_wkb(cache.read_bytes()), *box.bounds))
                if not part.is_empty:
                    parts.append(transform(project, part))
            public = sh.union_all(parts)
            v = depth(p, public)
            save(file, dict(**v, remaining=clean[key].difference(public).wkb_hex))
            print(key, v, flush=True)
        except Exception as exc:
            msg = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            print(key, msg, flush=True)
            save(file, dict(pending_retry=msg))
            if "403" in msg:
                break


def catalog():
    nw.W = W / "native"
    lots = full_lots()
    for prefix in ["53037-21-12", "53073-39"]:
        w = nw.folder(prefix)
        save(
            w / "geo",
            {
                k: sh.geometry.mapping(transform(inverse, g))
                for k, g in lots.items()
                if k.startswith(prefix)
            },
        )
        try:
            nw.survey(prefix)
        except RuntimeError as exc:
            if str(exc) != "HTTP 504" or not (w / "dem").exists():
                raise
            print(prefix, "LPC HTTP 504")


def neighbors():
    from snowrecon_pnw_sweep import SOURCES

    nw.W = W
    url, fields = SOURCES["WA"]
    w = W / "ring"
    w.mkdir(exist_ok=True)
    meta = nw.fetch(w, url, dict(f="json"))
    assert "ORIG_PARCEL_ID" in {x["name"] for x in meta["fields"]}
    geo = full_lots()
    hits = citations()
    for key, p in geo.items():
        if not key.startswith(("53037-21-12", "53037-21-11", "53073-39")):
            continue
        path = w / key
        if path.exists():
            continue
        adjacent = {}
        for a, g in nw.query(w, url, fields, bounds=transform(inverse, p.buffer(6)).bounds):
            k = str(a["ORIG_PARCEL_ID"] or "").strip()
            if k == key[6:] or not old.re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", k):
                continue
            q = transform(project, g)
            gap = p.distance(q)
            if gap <= 5:
                adjacent[k] = dict(
                    gap_m=gap,
                    prior=sorted(
                        hits["Kittitas" if key.startswith("53037") else "Whatcom", k] | hits[None, k]
                    ),
                    in_screen=key[:6] + k in geo,
                )
        save(path, adjacent)
        print(key, len(adjacent))


def download(prefix):
    nw.W = W / "native"
    w = nw.folder(prefix)
    for item in read(w / "dem")["items"]:
        if prefix.startswith("53037") and "x62y" not in item["downloadURL"]:
            continue
        if prefix.startswith("53073") and "x57y" not in item["downloadURL"]:
            continue
        nw.tile(prefix, item)


def flags():
    import snowrecon_rank64 as lane
    from snowrecon_pnw_sweep import SOURCES
    from statistics import median

    nw.W = W
    w = W / "flags"
    w.mkdir(exist_ok=True)
    lane.W = w
    lane.config()
    clubs = lane.irs("WA")
    print("club records", len(clubs))
    values = {}
    for prefix in ("53037-21-12", "53073-39"):
        geo = read(W / "native" / prefix / "geo")
        region = sh.union_all([sh.geometry.shape(g) for g in geo.values()])
        records = {}
        for a, g in nw.query(
            w,
            SOURCES["WA"][0],
            "ORIG_PARCEL_ID,VALUE_BLDG,VALUE_LAND",
            bounds=region.buffer(0.002).bounds,
        ):
            k = prefix[:6] + str(a["ORIG_PARCEL_ID"]).strip()
            v = a["VALUE_LAND"]
            b = a["VALUE_BLDG"]
            records[k] = (
                float(v) / g.area if v and g.area else None,
                float(b) > 0 if b is not None else None,
            )
        prices = [v for v, b in records.values() if v]
        for key in geo:
            v, b = records.get(key, (None, None))
            values[key] = dict(
                improved=b,
                high_value=v >= 3 * median(prices) if v else None,
                classification="unknown",
                block=None,
                irs="incomplete",
                subdivision="unknown",
            )
    save(w / "values", dict(lots=values, club_records=len(clubs)))


def ranking():
    from snowrecon_rank64 import verdict

    op = read(W / "ski.json")
    data = read(W / "results")
    rows = data["rows"]
    for k, r in rows.items():
        r["rule10"] = next(
            (verdict(op[j], {}) for j in k.split("+") if verdict(op[j], {}) != "unresolved"),
            "unresolved",
        )
        r["eligible"] = (
            r["rule10"] == "unresolved"
            and r.get("vertical_m", 0) >= 150
            and (r.get("proxy_m") or 0) >= 140
            and all("depth_m" in data["checks"][j] for j in k.split("+"))
        )
    keys = sorted(
        rows,
        key=lambda k: (
            rows[k]["rule10"] != "unresolved",
            -(rows[k].get("proxy_m") or 0),
            k.count("+"),
            k,
        ),
    )
    return rows, keys, [k for k in keys if rows[k]["eligible"]][:15]


def measure(prefix):
    nw.W = W / "native"
    w = nw.folder(prefix + "-measure")
    _, keys, top = ranking()
    groups = layouts()[1]
    geo = {k: transform(inverse, groups[k]) for k in top if k.startswith(prefix)}
    items = [
        r
        for r in read(nw.folder(prefix) / "dem")["items"]
        if (nw.W / Path(r["downloadURL"]).name).exists()
    ]
    assert items
    for item in items:
        proof = read((nw.W / Path(item["downloadURL"]).name).with_suffix(".proof"))
        assert proof["native"] == proof["verified"]
    save(w / "dem", dict(items=items))
    z, t, meta = nw.grid(w, geo)
    p = sh.union_all(list(geo.values()))
    roads = nw.n.roads(p, p.centroid.x)
    assert roads is not None
    rows = {}
    for k, g in geo.items():
        assert all((W / "ring" / j).exists() for j in k.split("+"))
        assert (W / "flags/values").exists()
        r = nw.measure(w, k, g, z, t, roads)
        rows[k] = r
        print(k, r["status"], r.get("assessment"), r["missing"], r.get("return_m"), flush=True)
        save(w / "rows", rows)


PUBLIC = ROOT / "docs/snowrecon_us/cascades"


def publish():
    PUBLIC.mkdir(exist_ok=True, parents=True)
    from snowrecon_rank61 import travel

    stations = read(OUT / "stations.json")
    nodes = []
    fits = {}
    for x in csv.DictReader((OUT / "nodes.csv").open()):
        j = tuple(x[k] for k in ["n", "r2", "floor_m", "stations"])
        nodes.append(
            [
                int(x["easting"]) // 2000,
                int(x["northing"]) // 2000,
                list(stations["counties"]).index(x["county"]),
                fits.setdefault(j, len(fits)),
            ]
        )
    save(
        PUBLIC / "grid.json",
        dict(
            names=NAMES,
            nodes=nodes,
            fits=list(fits),
            ghcn={k: x["ghcn"] for k, x in stations["stations"].items()},
        ),
    )
    sources = {}
    counties = {}
    for code, name in codes().items():
        boxes = []
        points = read(W / (code + ".points"))
        assert not points["missing"]
        for file in sorted(W.glob(code + ".*.lots")):
            d = read(file)
            sources[code] = d["url"]
            if d["bounds"] is None:
                continue
            boxes.append(
                dict(
                    bounds=d["bounds"],
                    records=len(d["rows"]),
                    unkeyed=sum(k is None for k, g in d["rows"]),
                    retry=d.get("pending_retry"),
                )
            )
        counties[code] = dict(
            county=name,
            boxes=boxes,
            ring=read(W / "supplement") if code == "53037" else {},
            lots=read(W / (code + ".screen"))["rows"],
        )
    save(OUT / "parcels.json", counties)
    checks, groups = layouts()
    rows, order, top = ranking()
    assert checks == read(W / "results")["checks"] and set(rows) == set(groups)
    distance = travel({k: transform(inverse, g) for k, g in groups.items()})
    for k in rows:
        rows[k]["getting_there_km"] = distance[k]
    op = read(W / "ski.json")
    save(
        OUT / "triage.json",
        dict(sma=checks, operating=op, layouts={k: rows[k] for k in order}, selected=top),
    )
    measure_rows = {}
    windows = {}
    for w in (W / "native").glob("*-measure"):
        measure_rows.update(read(w / "rows"))
        windows[w.name] = read(w / "block.info")
    assert set(measure_rows) == set(top)
    save(
        OUT / "lidar.json",
        dict(
            layouts={k: measure_rows[k] for k in top},
            windows=windows,
            proofs=[read(f) for f in sorted((W / "native").glob("*.proof"))],
            review=read(W / "flags/values"),
            neighbors={p.name: read(p) for p in sorted((W / "ring").glob("53*"))},
            wa_dnr="HTTP 403 (#542), no bypass",
            state_controls=0,
        ),
    )
    logs = [
        json.loads(line)
        for name in ["log", "transfer"]
        for path in sorted(W.rglob(name))
        for line in path.read_text().splitlines()
        if json.loads(line).get("url")
    ]
    total = sum(x["bytes"] for x in logs)
    low = min(min(x["before"], x["after"]) for x in logs)
    assert total <= 2**31 and low >= 5 * 2**30
    save(
        OUT / "sources.json", dict(requests=logs, bytes=total, minimum_free_bytes=low, services=sources)
    )
    print(total, low)
    cards = []
    for k in top:
        m = measure_rows[k]
        cards.append(
            dict(
                key=k,
                proxy=rows[k]["proxy_m"],
                travel=distance[k],
                result={j: v for j, v in m.items() if j not in ("routes", "gates", "fit")},
                floor=m["fit"]["floor_m"],
                clear={j: v["clear"] for j, v in m.get("routes", {}).items()},
                flags=[read(W / "flags/values")["lots"][j] for j in k.split("+")],
            )
        )
    save(PUBLIC / "cards.json", cards)


def outside():
    from snowrecon_pnw_sweep import SOURCES

    w = W / "ring"
    nw.W = W
    code = "53037"
    ids = sorted(
        {
            j
            for f in w.glob(code + "-*")
            for j, r in read(f).items()
            if not r["prior"] and j not in read(W / (code + ".screen"))["rows"]
        }
    )
    url, fields = SOURCES["WA"]
    pad, edge = fees("WA")
    boundary = areas()[code]
    rows = {}
    extra = []
    for a, g in nw.query(w, url, fields, where="ORIG_PARCEL_ID IN (" + ",".join(map(repr, ids)) + ")"):
        k = a["ORIG_PARCEL_ID"]
        extra.append([k, g.wkb_hex])
        p = transform(project, g)
        q = p.intersection(boundary)
        gap = q.distance(edge.geometries[edge.nearest(q)]) if q.area else None
        rows[k] = dict(gap_m=gap, area_m2=p.area, in_mask_m2=q.area, pad=depth(p, local(pad, p)))
    assert set(ids) == set(rows)
    print(rows)
    save(W / "supplement", rows)
    save(W / "53037.ring.lots", dict(url=url, bounds=None, rows=extra))


def operating():
    import snowrecon_rank66 as prior

    prior.W = W / "ski"
    prior.config()
    geo = {k: transform(inverse, g) for k, g in full_lots().items()}
    prior.footprints(geo)
    save(W / "ski.json", {k: read(prior.h.folder(k) / "footprint") for k in geo})
