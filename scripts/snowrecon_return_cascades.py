"""Terrain before parcel intersection in the two published Oregon and Washington R0 masks."""

import os, json, csv, math
from pathlib import Path
from collections import Counter, defaultdict
from unittest.mock import patch
import numpy as np
import rasterio as rio
from pyproj import Transformer
import snowrecon_cascades as prev
from snowrecon_cascades import ROOT, sh, transform, read, save, nw, fs, DEM, old

W = Path(os.environ.get("RETURN_WORK", "/tmp/sr73"))
D = ROOT / "data"
OUT = D / "snowrecon_us_return_cascades"
MASKS = {"eor": old.OUT, "cascades": prev.OUT}


def calibration():
    W.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True, parents=True)
    rows = {}
    for tab, pid in [("warners-east-cascades", "1710000000101"), ("pnw-sweep", "27082500100100")]:
        a = next(
            x
            for x in read(ROOT / "docs/snowrecon_us" / tab / "index.json")["rows"]
            if pid in x["parcel"]
        )
        k = a["snowrecon_id"]
        m = (
            read(D / "snowrecon_us_or3_pair/results.json")["layouts"]["1710000000101+1710000000103"][
                "terrain"
            ]
            if tab.startswith("warners")
            else read(D / "snowrecon_us_rank_nw/sites.json")[k]["layouts"][pid]
        )
        p = transform(prev.project, sh.geometry.shape(a["geometry"]))
        for tile in fs.terrain_files(transform(prev.inverse, p.buffer(60))):
            src = DEM / f"USGS_13_{tile}.tif"
            assert src.is_file(), src
            dst = W / (tile + ".tif")
            if not dst.exists():
                dst.symlink_to(src)
        f = prev.proxy(p, prev.inverse, W)
        rows[k] = dict(
            proxy_m=f.get("proxy_m"), lidar_m=m["return_m"], floor_m=f["fit"]["floor_m"], source=tab
        )
    tri = read(prev.OUT / "triage.json")["layouts"]
    for code in ("53037", "53073"):
        k, m = next(
            (k, m) for k, m in read(prev.OUT / "lidar.json")["layouts"].items() if k.startswith(code)
        )
        rows[k] = dict(
            proxy_m=tri[k]["proxy_m"], lidar_m=m["return_m"], floor_m=m["fit"]["floor_m"], source="#556"
        )
    for r in rows.values():
        assert r["proxy_m"] > 0 and r["lidar_m"] > 0
        r["ratio"] = r["lidar_m"] / r["proxy_m"]
    k = "03113011000100"
    m = read(D / "snowrecon_us_rank66/klickitat.json")["layouts"][k]
    assert m["vertical_m"] == 0
    rows[k] = dict(
        lidar_m=m["return_m"],
        vertical_m=m["vertical_m"],
        floor_m=m["fit"]["floor_m"],
        source="Klickitat 277 (#530)",
        ratio=None,
        reason="No above-floor vertical on the only complete alternative. Original pair has incomplete lidar.",
    )
    print(rows)
    save(OUT / "calibration.json", rows)


def nodes(region):
    return {
        (int(x["easting"]), int(x["northing"])): (
            float(x["floor_m"]),
            int(x["n"]),
            float(x["r2"]),
            x["county"],
        )
        for x in csv.DictReader((MASKS[region] / "nodes.csv").open())
        if x["floor_m"]
    }


def inv(region):
    return prev.inverse if region == "cascades" else old.inverse


def tilemap(region):
    result = defaultdict(list)
    for x, y in nodes(region):
        for tile in fs.terrain_files(
            transform(inv(region), sh.box(x - 1010, y - 1010, x + 1010, y + 1010))
        ):
            result[tile].append((x, y))
    return result


def gate():
    rows = read(OUT / "calibration.json")
    assert sum(bool(r["ratio"]) for r in rows.values()) >= 3


def overview(w, tile):
    import requests
    from snowrecon_bitterroot import AWS

    url = AWS + tile + "/USGS_13_" + tile + ".tif"
    path = w / (tile + ".tif")

    def get(a, b):
        r = dict(url=url, start=a, end=b, bytes=0, before=nw.guard())
        try:
            with requests.get(
                url, headers={"Range": f"bytes={a}-{b}"}, timeout=65, stream=True
            ) as result:
                r["http"] = result.status_code
                assert result.status_code == 206 and result.headers["Content-Range"].startswith(
                    f"bytes {a}-{b}/"
                )
                total = int(result.headers["Content-Range"].split("/")[-1])
                data = result.content
                r["bytes"] = len(data)
                assert len(data) == b - a + 1
                with path.open("r+b" if path.exists() else "wb") as stream:
                    stream.truncate(total)
                    stream.seek(a)
                    stream.write(data)
        finally:
            r["after"] = nw.guard()
            with (w / "log").open("a") as log:
                print(json.dumps(r), file=log)

    if not path.exists():
        get(0, 262143)
        with rio.open(path, overview_level=2) as src:
            end = max(
                int(src.get_tag_item(f"BLOCK_OFFSET_{j}_{i}", "TIFF", 1))
                + int(src.get_tag_item(f"BLOCK_SIZE_{j}_{i}", "TIFF", 1))
                for (i, j), _ in src.block_windows(1)
            )
            assert end < 32 * 2**20
        if end > 262144:
            get(262144, end - 1)
    return path


def prefilter(region):
    gate()
    w = W / region
    w.mkdir(exist_ok=True)
    nw.W = w
    heights = {}
    missing = {}
    remote = []
    for tile, xy in tilemap(region).items():
        src = DEM / f"USGS_13_{tile}.tif"
        before = nw.guard()
        try:
            if not src.exists():
                src = overview(w, tile)
                remote.append(tile)
            with rio.open(src, overview_level=2) as ds:
                z = ds.read(1, masked=True).filled(np.nan)
                for p in xy:
                    x, y = p
                    bounds = transform(
                        inv(region), sh.box(x - 1010, y - 1010, x + 1010, y + 1010)
                    ).bounds
                    win = ds.window(*bounds)
                    a, b = win.toslices()
                    part = z[a, b]
                    if not np.isfinite(part).any():
                        continue
                    lo, hi = heights.get(p, (1e6, -1e6))
                    heights[p] = (min(lo, float(np.nanmin(part))), max(hi, float(np.nanmax(part))))
            print(region, tile, len(xy), before, flush=True)
        except Exception as e:
            print(tile, type(e).__name__, str(e)[:100], flush=True)
            missing[tile] = type(e).__name__
    data = nodes(region)
    active = [p for p, (a, b) in heights.items() if b >= data[p][0] and b - a >= 150]
    save(
        w / "prefilter",
        dict(active=active, missing=missing, remote=remote, void=len(data) - len(heights)),
    )
    print("active", region, len(active), flush=True)


def ranges(region):
    gate()
    w = W / region
    nw.W = w
    d = read(w / "prefilter")
    terrain = fs.terrain_files
    with patch.multiple(old, W=w, inverse=inv(region), grid_lots=lambda: {}), patch.object(
        fs,
        "terrain_files",
        lambda p: [t for t in terrain(p) if t in d["remote"] and t not in d["missing"]],
    ):
        old.tiles([sh.box(x - 1000, y - 1000, x + 1000, y + 1000) for x, y in d["active"]])
    save(w / "complete", True)


def raster(region):
    from rasterio.warp import reproject, Resampling
    from rasterio.features import geometry_mask
    from contextlib import ExitStack

    w = W / region
    nw.W = w
    assert (w / "complete").exists()
    data = read(w / "prefilter")
    nodeset = nodes(region)
    xy = sorted(map(tuple, data["active"]))
    epsg = 32610 if region == "cascades" else 32611
    proj = Transformer.from_crs(4326, epsg, always_xy=True).transform
    area = sh.union_all(
        [
            transform(proj, sh.geometry.shape(x["geometry"]))
            for x in read(MASKS[region] / "mask.geojson")["features"]
        ]
    )
    sh.prepare(area)
    before = nw.guard()
    assert before > 5 * 2**30 + len(xy) * 200 * 200 * 6
    z = np.memmap(w / "z", mode="w+", shape=(len(xy), 200, 200), dtype="float32")
    zones = np.memmap(w / "zone", mode="w+", shape=z.shape, dtype="uint8")
    index = {p: i for i, p in enumerate(xy)}
    void = 0
    with ExitStack() as stack, (w / "neighbors").open("w") as out:
        files = {}
        for i, (x, y) in enumerate(xy):
            dst = rio.Affine(10, 0, x - 1010, 0, -10, y + 1010)
            bounds = transform(inv(region), sh.box(x - 1040, y - 1040, x + 1040, y + 1040)).bounds
            a = np.full((202, 202), np.nan, "float32")
            for tile in fs.terrain_files(sh.box(*bounds)):
                if tile in data["missing"]:
                    continue
                if tile not in files:
                    path = DEM / f"USGS_13_{tile}.tif"
                    if not path.exists():
                        path = w / (tile + ".tif")
                    if not path.exists():
                        continue
                    nw.guard()
                    files[tile] = stack.enter_context(rio.open(path))
                ds = files[tile]
                win = ds.window(*bounds).intersection(rio.windows.Window(0, 0, ds.width, ds.height))
                win = rio.windows.Window.from_slices(*win.toslices())
                raw = ds.read(1, window=win, masked=True).filled(np.nan)
                reproject(
                    raw,
                    a,
                    src_transform=ds.window_transform(win),
                    src_crs=ds.crs,
                    dst_transform=dst,
                    dst_crs=epsg,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                    init_dest_nodata=False,
                    resampling=Resampling.bilinear,
                )
            if not np.isfinite(a[1:-1, 1:-1]).any():
                void += 1
            slope = np.hypot(*np.gradient(a, 10))[1:-1, 1:-1]
            m = a[1:-1, 1:-1].copy()
            box = sh.box(x - 1000, y - 1000, x + 1000, y + 1000)
            if not area.covers(box):
                keep = geometry_mask(
                    [area.intersection(box)], m.shape, dst * rio.Affine.translation(1, 1), invert=True
                )
                m[~keep] = np.nan
            m[m < nodeset[x, y][0]] = np.nan
            z[i] = m
            t15, t25, t35, t45 = np.tan(np.deg2rad([15, 25, 35, 45]))
            zones[i] = np.where(
                np.isfinite(m),
                np.select(
                    [
                        (slope >= t15) & (slope <= t25),
                        (slope > t25) & (slope <= t35),
                        (slope > t35) & (slope <= t45),
                        slope > t45,
                    ],
                    [1, 2, 3, 4],
                    5,
                ),
                0,
            )
            print(
                *(index.get((x + j * 2000, y - k * 2000), -1) for k in (-1, 0, 1) for j in (-1, 0, 1)),
                file=out,
            )
            if i % 500 == 0:
                print(region, i, len(xy), flush=True)
    save(w / "grid", dict(nodes=xy, void=void, before=before, after=nw.guard()))


def ledger():
    docs = ROOT / "docs/snowrecon_us"
    claims = read(D / "snowrecon_us_lidar_claims.json")
    prior = {
        k
        for k, v in claims.items()
        if v["status"]
        in ("measured", "confirmed", "confirmed_with_steep_review", "weakened", "fails_on_lidar")
    }
    prior.update(
        k
        for k, v in read(D / "snowrecon_us_or3_pair/results.json")["layouts"].items()
        if v.get("terrain", {}).get("status") == "measured"
    )
    for file in sorted(D.glob("snowrecon_us_rank*/sites.json")):
        for v in read(file).values():
            if isinstance(v, dict) and isinstance(v.get("layouts"), dict):
                prior.update(
                    k
                    for k, m in v["layouts"].items()
                    if isinstance(m, dict) and m.get("status") == "measured"
                )
    records = []
    tabs = [
        s + "/index"
        for s in [
            "central-cascades",
            "wa-west",
            "east-or",
            "pnw-sweep",
            "pnw-assemblies",
            "pnw-recovery",
            "or-gaps",
            "orwa-assemblies-2",
            "orwa-assemblies-3",
            "warners-east-cascades",
            "south-cascades",
        ]
    ]
    tabs += ["owner-blocks/west/" + s + "/layouts" for s in ["or", "wa"]] + [
        "fs-edge/" + s for s in ["or", "wa-north", "wa-south"]
    ]
    for tab in tabs:
        for a in read(docs / (tab + ".json"))["rows"]:
            key = "+".join(sorted(j.strip() for j in str(a.get("parcel", "")).split("+")))
            if key in prior and a.get("geometry"):
                records.append((a["snowrecon_id"], sh.make_valid(sh.geometry.shape(a["geometry"]))))
    # Save the previously measured polygons for offline deduplication.
    cache = OUT / "measured556.json"
    if not cache.exists():
        layouts = prev.layouts()[1]
        save(
            cache,
            {
                k: sh.geometry.mapping(transform(prev.inverse, layouts[k]))
                for k in read(prev.OUT / "lidar.json")["layouts"]
            },
        )
    for k, g in read(cache).items():
        records.append(("#556 " + k, sh.geometry.shape(g)))
    return [k for k, g in records], sh.STRtree([g for k, g in records])


def paths(region, ids, index):
    w = W / region
    data = nodes(region)
    grid = read(w / "grid")
    centres = np.array(grid["nodes"])
    z = np.memmap(w / "z", mode="r", dtype="float32")
    area = sh.union_all(
        [sh.geometry.shape(a["geometry"]) for a in read(MASKS[region] / "mask.geojson")["features"]]
    )
    sh.prepare(area)
    for line in (w / "paths").open():
        h, s, n, *route = map(int, line.split())
        top, bottom = route[0], route[-1]
        idx = np.array([h, *route])
        xy = centres[idx // 40000]
        x = xy[:, 0] + (idx % 200) * 10 - 995
        y = xy[:, 1] - (idx % 40000 // 200) * 10 + 995
        ll = np.column_stack(inv(region)(x, y))
        path = sh.LineString(ll[1:])
        fit = data[tuple(xy[-1])]
        assert z[bottom] >= fit[0]
        prop = dict(
            region=region,
            top_m=float(z[top]),
            bottom_m=float(z[bottom]),
            return_m=float(z[top]) - float(z[bottom]),
            upper_m=float(z[h]) - float(z[top]),
            upper_xy=ll[0].tolist(),
            upper_distance_m=math.sqrt(int(x[0] - x[1]) ** 2 + int(y[0] - y[1]) ** 2),
            upper_cells=n,
            steep_pct=100 * s / n,
            floor_m=fit[0],
            n=fit[1],
            r2=fit[2],
            county=fit[3],
            node=xy[-1].tolist(),
        )
        prop["citations"] = [ids[j] for j in index.query(path, predicate="covered_by")]
        prop["mask_edge"] = not area.covers(path)
        yield dict(
            type="Feature",
            properties=prop,
            geometry=dict(type="LineString", coordinates=np.column_stack((ll[1:], z[route])).tolist()),
        )


def shortlist():
    gate()
    ids, index = ledger()
    rows = [r for reg in MASKS for r in paths(reg, ids, index)]
    rows.sort(key=lambda r: (-r["properties"]["return_m"], -r["properties"]["upper_m"]))
    top = []
    for i, r in enumerate(rows):
        p = r["properties"]
        p["ordinal"] = i + 1
        if not p["citations"] and not p["mask_edge"] and len(top) < 40:
            top.append(r)
    print(len(ids), len(rows), Counter(r["properties"]["county"] for r in top))
    save(OUT / "corridors.geojson", dict(type="FeatureCollection", features=rows))
    for a in top:
        a["geometry"]["coordinates"] = [pt[:2] for pt in a["geometry"]["coordinates"]]
    save(W / "top", top)
    save(
        OUT / "runs.json",
        {
            reg: dict(
                qualified=len(nodes(reg)),
                active=len(read(W / reg / "grid")["nodes"]),
                void=read(W / reg / "grid")["void"],
                missing=read(W / reg / "prefilter")["missing"],
                disk={k: read(W / reg / "grid")[k] for k in ("before", "after")},
                counts=(W / reg / "counts").read_text().strip(),
                meter=nw.logs(W / reg),
            )
            for reg in MASKS
        },
    )


def land():
    gate()
    assert (OUT / "corridors.geojson").exists()
    rows = read(W / "top")
    with patch.object(prev, "W", W):
        for st in ["OR", "WA"]:
            fee, edge = prev.fees(st)
            for a in rows:
                p = a["properties"]
                if (st == "OR") != p["county"].startswith("41"):
                    continue
                line = transform(prev.project, sh.geometry.shape(a["geometry"]))
                public = prev.local(fee, line)
                fed = prev.local(edge, line)
                p.update(
                    length_m=line.length,
                    public_m=line.intersection(public).length,
                    federal_m=line.intersection(fed).length,
                    base_public=public.covers(sh.Point(line.coords[-1])),
                    public_only=public.covers(line),
                    federal_only=fed.covers(line),
                )
                print(
                    p["ordinal"],
                    p["county"],
                    round(p["return_m"], 1),
                    p["public_only"],
                    p["federal_only"],
                    round(line.difference(public).length, 1),
                )
    save(W / "pad", rows)


def crosscheck():
    gate()
    assert (OUT / "corridors.geojson").exists() and len(read(W / "pad")) == 40
    from snowrecon_pnw_sweep import SOURCES
    from snowrecon_rank61 import h

    regions = {**prev.codes(), **old.NAMES}
    rows = read(W / "pad")
    w = W / "land"
    w.mkdir(exist_ok=True)
    nw.W = w
    groups = defaultdict(list)
    for a in rows:
        groups[(a["properties"]["county"], tuple(a["geometry"]["coordinates"][-1]))].append(a)
    for (code, _), group in groups.items():
        name = regions[code]
        bounds = (
            sh.union_all([sh.geometry.shape(x["geometry"]) for x in group])
            .envelope.buffer(0.0001)
            .bounds
        )
        url, field = SOURCES["WA" if code.startswith("53") else name]
        target = w / str(group[0]["properties"]["ordinal"])
        if target.exists():
            continue
        results = {
            str(a["properties"]["ordinal"]): dict(county_name=name, parcel_service=url) for a in group
        }
        try:
            query = dict(
                f="json",
                where="1=1",
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                returnGeometry="false",
                outFields="OBJECTID,ADMIN_AGENCY_CODE",
            )
            response = nw.fetch(w, h.SMA + "/query", query)
            assert not response.get("exceededTransferLimit")
            layers = []
            for f in response["features"]:
                attr = f["attributes"]
                oid = str(attr["OBJECTID"])
                path = w / ("sma" + oid)
                if not path.exists():
                    d = nw.fetch(
                        w,
                        h.SMA + "/query",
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
                    assert len(d["features"]) == 1
                    path.write_bytes(sh.geometry.shape(d["features"][0]["geometry"]).wkb)
                g = sh.make_valid(sh.clip_by_rect(sh.from_wkb(path.read_bytes()), *bounds))
                layers.append((attr["ADMIN_AGENCY_CODE"], g))
            for a, r in zip(group, results.values()):
                p = sh.geometry.shape(a["geometry"])
                r.update(
                    sma=sorted({str(agency) for agency, g in layers if p.intersects(g)}),
                    sma_public=sh.union_all(
                        [g for agency, g in layers if agency and agency not in ("PVT", "UNK")]
                    ).covers(p),
                )
        except Exception as e:
            for r in results.values():
                r["sma_retry"] = str(e) if isinstance(e, RuntimeError) else type(e).__name__
        try:
            field = "ORIG_PARCEL_ID" if code.startswith("53") else field.split(",")[-1]
            lots = list(nw.query(w, url, field, bounds=bounds))
            for a, r in zip(group, results.values()):
                p = transform(prev.project, sh.geometry.shape(a["geometry"]))
                r["intersections"] = []
                for attr, g in lots:
                    g = transform(prev.project, g)
                    if not g.intersects(p):
                        continue
                    k = str(attr.get(field) or "").strip()
                    base = g.covers(sh.Point(p.coords[-1]))
                    share = p.intersection(g).length / p.length
                    r["intersections"].append(
                        dict(
                            lot=k if old.re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", k) else None,
                            share=share,
                            base=base,
                            eligible_geometry=base or share >= 0.5,
                        )
                    )
        except Exception as e:
            for r in results.values():
                r["parcel_retry"] = str(e) if isinstance(e, RuntimeError) else type(e).__name__
        for x in results.values():
            for lot in x.get("intersections", []):
                if lot["lot"] is None:
                    lot["reason"] = "county parcel ID missing or unusable"
        save(target, results)
        print(
            code,
            target.name,
            [
                (
                    v.get("sma"),
                    v.get("sma_retry"),
                    v.get("parcel_retry"),
                    len(v.get("intersections", [])),
                )
                for v in results.values()
            ][:1],
            flush=True,
        )


def ski():
    import snowrecon_rank66 as lane

    lane.W = W / "ski"
    lane.config()
    geo = {str(a["properties"]["ordinal"]): sh.geometry.shape(a["geometry"]) for a in read(W / "pad")}
    lane.footprints(geo)
    save(W / "ski.json", {k: read(lane.h.folder(k) / "footprint")["distance_m"] for k in geo})


PUBLIC = ROOT / "docs/snowrecon_us/return-cascades"


def publish():
    from snowrecon_rank64 import verdict

    PUBLIC.mkdir(parents=True, exist_ok=True)
    checks = {k: v for file in (W / "land").glob("[0-9]*") for k, v in read(file).items()}
    ski_dist = read(W / "ski.json")
    result = []
    bases = {}
    chart = []
    raw = read(OUT / "corridors.geojson")
    for a in read(W / "pad"):
        p = a["properties"]
        ordinal = p["ordinal"]
        i = str(ordinal)
        check = checks[i]
        if "parcel_retry" in check or "sma_retry" in check:
            from urllib.parse import urlparse

            host = "gis.blm.gov" if "sma_retry" in check else urlparse(check["parcel_service"]).hostname
            land_status = f"pending_retry ({host})"
        elif p["public_only"] and check.get("sma_public") and set(check["sma"]) <= {"USFS", "NPS"}:
            land_status = "public_corridor (no private lot)"
        else:
            raise ValueError(f"New private or disputed land at {ordinal}, review before release")
        for lot in check.get("intersections", []):
            if lot["lot"] is None:
                lot["reason"] = "county parcel ID missing or unusable"
        base = tuple(a["geometry"]["coordinates"][-1])
        p.update(
            check,
            base_group=bases.setdefault(base, len(bases) + 1),
            land=land_status,
            operating_distance_m=ski_dist[i],
            rule10=verdict(dict(inside=ski_dist[i] == 0, distance_m=ski_dist[i]), {}),
        )
        result.append(p)
        chart.append(dict(p, path=raw["features"][ordinal - 1]["geometry"]["coordinates"]))
    save(OUT / "top40.json", result)
    save(OUT / "land-sources.json", nw.logs(W / "land"))
    save(
        OUT / "handoff.json",
        dict(
            regional_verdict="superseded by snowrecon_us_gate74_cascades/handoff.json (SEARCH-GATE-2 partial coverage)",
            blocks=[],
            measured=[],
            rule7=[],
            reason=dict(Counter(x["land"] for x in result)),
            wa_dnr="HTTP 403 recorded in #542, no bypass",
        ),
    )
    save(PUBLIC / "cards.json", sorted(chart, key=lambda r: r["rule10"] != "unresolved"))
    print(len(bases), Counter(x["rule10"] for x in result), Counter(tuple(x["sma"]) for x in result))
