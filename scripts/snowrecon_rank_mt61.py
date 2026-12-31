"""Native elevation source audit and Montana R0 triage. No tier writes."""

import datetime, sys, subprocess, itertools
from unittest.mock import patch
import requests
import numpy as np
from rasterio.warp import transform_bounds
import snowrecon_rank_mt59 as prev
from snowrecon_rank_mt59 import old, n, b, rb, e, sh, transform, save, read
from snowrecon_lidar_ept_path import TNM, MT, compare
from snowrecon_jeff_lpc import PDAL

W = e.ROOT / ".west/r61"
OUT = e.D / "snowrecon_us_rank_mt61"
CARD = e.DOC / "rank-mt61.json"
UID = "ASM-MT-A649EAA143C999F5"
BR = "BR-13156417101100000"
REF = read(prev.OUT / "sites.json")[UID]
GRID = REF["coverage"]["grid"]
BBOX = ",".join(map(str, transform_bounds(GRID["epsg"], 4326, *GRID["bounds"])))
RANKS = (
    174,
    175,
    176,
    177,
    179,
    181,
    182,
    185,
    186,
    189,
    191,
    193,
    194,
    203,
    204,
    205,
    206,
    207,
)
TILES = "https://utility.arcgis.com/usrsvcs/servers/b15be921821140888918f66675c24b1b/rest/services/GEOINFO/LidarInventory/MapServer/0"


def init():
    prev.W = W
    prev.RANKS = RANKS
    prev.init()


def get(key, url, params=None, headers=None, limit=30000000):
    if (W / key).exists():
        return
    assert rb.disk() - limit >= 5 * 2**30
    row = dict(
        url=url,
        params=params,
        date=str(datetime.date.today()),
        before=rb.disk(),
        bytes=0,
    )
    data = bytearray()
    try:
        with requests.get(
            url, params=params, headers=headers, stream=True, timeout=55
        ) as r:
            row["status"] = r.status_code
            if r.status_code not in (200, 206):
                return
            for buf in r.iter_content(65536):
                n.locked_reserve(len(buf))
                row["bytes"] += len(buf)
                if row["bytes"] > limit:
                    raise ValueError("source limit")
                data.extend(buf)
            (W / key).write_bytes(data)
    except requests.RequestException as err:
        row["error"] = type(err).__name__
    finally:
        row["after"] = rb.disk()
        save(W / (key + ".log"), row)
        print(key, row.get("status"), row["bytes"], flush=True)


def inventory():
    prev.require_floor(REF["fit"])
    for k, ds in [
        ("dem", "Digital Elevation Model (DEM) 1 meter"),
        ("lpc", "Lidar Point Cloud (LPC)"),
    ]:
        get(k, TNM, dict(bbox=BBOX, datasets=ds, max=500, outputFormat="JSON"))
    for k, url, fields in [
        ("msl", MT, "ProjectName,CollectionStatus,ProjectDownload"),
        ("tiles", TILES, "Tile_ID,ProjName,AcquisitionDate"),
    ]:
        get(
            k,
            url + "/query",
            dict(
                f="json",
                geometry=BBOX,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields=fields,
            ),
        )


QUADS = ["46112b8", "46112c8", "46113b1", "46113c1"]
BASE = "https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/"


def products():
    prev.require_floor(REF["fit"])
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(4) as pool:
        jobs = [
            pool.submit(
                get,
                q,
                BASE + q + ".zip",
                headers={"Range": "bytes=-131072"},
                limit=200000,
            )
            for q in QUADS
        ]
        jobs += [
            pool.submit(get, "us" + str(i) + ".tif", r["downloadURL"], limit=120000000)
            for i, r in enumerate(read(W / "dem")["items"])
        ]
        jobs += [
            pool.submit(
                get,
                "projects",
                MT + "/query",
                dict(
                    f="geojson",
                    geometry=BBOX,
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    outSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    returnGeometry="true",
                    outFields="ProjectName,CollectionStatus",
                ),
            )
        ]
        for j in jobs:
            j.result()


def footprint():
    geo = rb.collect(dict(id="r135-0", lots=REF["lots"]))
    assert read(W / "r135-0.ledger") == REF["block"]["ledger"]
    (W / "block").mkdir(exist_ok=True)
    save(W / "block/geo", geo)
    prev.lands("block")


def quality():
    get("dir", BASE)
    get("fields", MT, dict(f="json"))
    get(
        "quality",
        MT + "/query",
        dict(
            read(W / "msl.log")["params"],
            outFields="ProjectName,QualityLevel,HydroFlattened,Year_Collected,NativeVerticalUnits,Meets3DEP",
        ),
    )
    print(read(W / "quality")["features"])


def mask():
    with patch.object(b, "W", W / "block"):
        geo = b.polygons()
    g = sh.union_all(list(geo.values()))
    prev.require_floor(old.fit(g))
    _, p, _ = b.a.route.project(n.row(UID, g))
    x, y, X, Y = GRID["bounds"]
    t = b.a.Affine(1, 0, x, 0, -1, Y)
    need = b.a.geometry_mask([p.buffer(5)], (Y - y, X - x), t, invert=True)
    assert need.sum() == GRID["missing"]
    return t, need


def native():
    import hashlib, rasterio as rio
    from snowrecon_nv_mt_lidar_floor import identity

    t, need = mask()
    z = np.full(need.shape, np.nan, "float32")
    products = read(W / "dem")
    assert products["total"] == len(products["items"]) == 2
    rows = []
    for i, r in enumerate(products["items"]):
        path = W / f"us{i}.tif"
        assert path.stat().st_size == r["sizeInBytes"]
        win = next(rec for rec in GRID["windows"] if rec["url"] == r["downloadURL"])
        with rio.open(path) as src:
            assert src.res == (1.0, 1.0)
            w = rio.windows.Window(*win["window"])
            raw = src.read(1, window=w, masked=True).filled(np.nan)
            dest = np.full_like(z, np.nan)
            e.reproject(
                raw,
                dest,
                src_transform=src.window_transform(w),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=GRID["epsg"],
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=e.Resampling.nearest,
            )
            np.copyto(z, dest, where=np.isnan(z))
            rows.append(
                dict(
                    url=r["downloadURL"],
                    published=r["publicationDate"],
                    identity=identity(path),
                    window=win["window"],
                    valid=int(np.isfinite(dest[need]).sum()),
                )
            )
    digest = hashlib.sha256(z.tobytes()).hexdigest()
    print("grid", digest, GRID["sha256"], flush=True)
    assert digest == GRID["sha256"]
    save(
        W / "usgs",
        dict(
            tiles=rows,
            sha256=digest,
            valid=int(np.isfinite(z[need]).sum()),
            required=int(need.sum()),
        ),
    )


def members():
    import re, zipfile, io

    for q in QUADS:
        size = int(
            re.search(
                r'(\d+) <A HREF="[^"]+">' + q + r".zip", (W / "dir").read_text()
            ).group(1)
        )
        end = (W / q).read_bytes()
        for entry in zipfile.ZipFile(io.BytesIO(end)).infolist():
            if entry.filename.endswith("_HFDEM.tif") and (
                entry.filename.startswith("DEERLODGE")
                or (q in ("46112c8", "46113c1") and entry.filename.startswith("POWELL"))
            ):
                entry.header_offset += size - len(end)
                yield q, entry


def state():
    prev.require_floor(REF["fit"])
    import struct, zlib
    from concurrent.futures import ThreadPoolExecutor

    for q, item in members():
        name = item.filename.split("_")[0] + q
        target = W / (name + ".tif")
        if target.exists():
            continue
        assert rb.disk() - item.file_size * 2 > 5 * 2**30

        def part(offset, count):
            key = q + "-" + str(offset)
            get(
                key,
                BASE + q + ".zip",
                headers={"Range": f"bytes={offset}-{offset+count-1}"},
                limit=count,
            )
            data = (W / key).read_bytes()
            assert len(data) == count
            return data

        head = part(item.header_offset, 1024)
        length, extra = struct.unpack_from("<HH", head, 26)
        assert head[30 : 30 + length].decode() == item.filename
        start = item.header_offset + 30 + length + extra
        step = 4 * 2**20
        dec = zlib.decompressobj(-15)
        crc = 0
        with ThreadPoolExecutor(6) as pool, target.with_suffix(".tmp").open("wb") as f:
            for buf in pool.map(
                lambda i: part(start + i, min(step, item.compress_size - i)),
                range(0, item.compress_size, step),
            ):
                raw = dec.decompress(buf)
                crc = zlib.crc32(raw, crc)
                f.write(raw)
        assert (
            dec.eof
            and crc == item.CRC
            and target.with_suffix(".tmp").stat().st_size == item.file_size
        )
        target.with_suffix(".tmp").replace(target)
        print("complete", name, flush=True)


def controls():
    """Pick the most widely separated complete reference windows before seeing candidate heights."""
    import rasterio as rio
    from pyproj import Transformer
    from scipy.spatial.distance import cdist
    from rasterio.windows import Window
    from itertools import product

    results = {}
    with rio.open(W / "us1.tif") as src:
        tr = Transformer.from_crs(4326, src.crs, always_xy=True).transform
        valid = src.read_masks(1) > 0
        for feature in read(W / "projects")["features"]:
            name = feature["properties"]["ProjectName"].split("_")[0]
            if name not in ("DEERLODGE", "POWELL"):
                continue
            shape = transform(tr, sh.geometry.shape(feature["geometry"]))
            candidates = []
            for x, y in product(
                range(0, src.width - 240, 240), range(0, src.height - 240, 240)
            ):
                if not valid[y : y + 240, x : x + 240].all():
                    continue
                bounds = src.window_bounds(Window(x, y, 240, 240))
                if not shape.covers(sh.box(*bounds)):
                    continue
                project_bounds = transform_bounds(src.crs, 4326, *bounds)
                for q, west, south in zip(
                    QUADS,
                    [-113, -113, -113.125, -113.125],
                    [46.125, 46.25, 46.125, 46.25],
                ):
                    if sh.box(west, south, west + 0.125, south + 0.125).covers(
                        sh.box(*project_bounds)
                    ):
                        candidates.append(
                            dict(quad=q, offset=[x, y], bounds=list(bounds))
                        )
            print(name, len(candidates), {v["quad"] for v in candidates})
            if len(candidates) > 1:
                xy = [r["offset"] for r in candidates]
                dist = cdist(xy, xy)
                results[name] = [
                    candidates[i] for i in np.unravel_index(dist.argmax(), dist.shape)
                ]
            else:
                results[name] = candidates
    save(W / "control_windows", results)


def independent(pair):
    return (
        len(pair) >= 2
        and len({tuple(c["offset"]) for c in pair}) == len(pair)
        and all(c["accepted"] for c in pair)
        and all(
            max(abs(a - b) for a, b in zip(x["offset"], y["offset"])) >= 240
            for x, y in itertools.combinations(pair, 2)
        )
    )


def strict(covered, required, errors):
    return (
        0 < required
        and required >= covered >= 0.99 * required
        and len(errors) > 0
        and bool(np.all(np.abs(errors) <= 0.5))
    )


def metrics(z, t, datum):
    slope = e.slope(z, 3)
    from scipy.ndimage import binary_erosion

    mask = binary_erosion(np.ones(z.shape, dtype=bool))
    route = b.a.route
    run, _ = route.terrain.steep_runs(z, mask & (slope > 35), 3)
    g = sh.box(*b.a.rio.transform.array_bounds(*z.shape, t))
    line = route.descent(route.links(z, mask, g, t), z, slope, datum)
    return dict(
        vert_above_floor_m=route.us.above_floor(
            (z, mask, slope, 9), dict(floor_m=datum)
        )["vert_above_floor_m"],
        return_m=abs(float(z.flat[line[0]] - z.flat[line[-1]])) if line else 0.0,
        steep_max_run_m=float(run),
    )


def warp(path, t, shape, epsg, resampling):
    import rasterio as rio

    dest = np.full(shape, np.nan, "float32")
    with rio.open(path) as src:
        assert max(src.res) * src.crs.linear_units_factor[1] <= 1.001
        e.reproject(
            rio.band(src, 1),
            dest,
            src_nodata=src.nodata,
            dst_nodata=np.nan,
            dst_transform=t,
            dst_crs=epsg,
            resampling=resampling,
        )
    return dest


def paired(project, window):
    import rasterio as rio
    from rasterio.windows import Window

    with rio.open(W / "us1.tif") as src:
        w = Window(*window["offset"], 240, 240)
        assert src.read_masks(1, window=w).all()
        t = src.window_transform(w) * rio.Affine.scale(3)
        crs = src.crs
    path = W / (project + window["quad"] + ".tif")
    ref, obs = [
        warp(p, t, (80, 80), crs, e.Resampling.bilinear).astype(float)
        for p in (W / "us1.tif", path)
    ]
    valid = int(np.isfinite(obs).sum())
    if valid != 6400:
        return dict(
            **window, accepted=False, valid=valid, reason="incomplete state control"
        )
    datum = float(ref[1:-1, 1:-1].min())
    reference = metrics(ref, t, datum)
    observed = metrics(obs, t, datum)
    return dict(
        **window,
        valid=valid,
        datum=datum,
        reference=reference,
        observed=observed,
        **compare(reference, observed),
    )


def compare_state():
    for project, windows in read(W / "control_windows").items():
        if not all((W / (project + w["quad"] + ".tif")).exists() for w in windows):
            continue
        results = [paired(project, w) for w in windows]
        print(project, results, flush=True)
        save(W / (project + ".controls"), results)


def state_coverage():
    from snowrecon_nv_mt_lidar_floor import identity

    t, need = mask()
    union = np.zeros_like(need)
    eligible = np.zeros_like(need)
    tables = {}
    for project in ["DEERLODGE", "POWELL"]:
        controls = read(W / (project + ".controls"))
        valid = np.zeros_like(need)
        tiles = []
        for q, item in members():
            if not item.filename.startswith(project):
                continue
            path = W / (project + q + ".tif")
            z = warp(path, t, need.shape, GRID["epsg"], e.Resampling.nearest)
            cells = need & np.isfinite(z)
            valid |= cells
            tiles.append(
                dict(
                    url=BASE + q + ".zip",
                    member=item.filename,
                    compressed=item.compress_size,
                    crc=item.CRC,
                    identity=identity(path),
                    valid=int(cells.sum()),
                )
            )
            del z
        union |= valid
        if independent(controls):
            eligible |= valid
        tables[project] = dict(
            controls=controls,
            accepted=independent(controls),
            valid=int(valid.sum()),
            tiles=tiles,
        )
        print(project, tables[project]["valid"], flush=True)
    save(
        W / "state_coverage",
        dict(
            projects=tables,
            combined=int(union.sum()),
            accepted_cells=int(eligible.sum()),
            required=int(need.sum()),
        ),
    )


def closure():
    a = read(prev.OUT / "layouts.json")
    rows = a["layouts"]
    nearest = rows[a["closest"]]
    trim = rows[prev.TRIM]
    assert len(rows) == 9 and all(
        r["assessment"] == "fail" for k, r in rows.items() if k != prev.TRIM
    )
    assert trim["site"] is False and not trim["claim"]
    return dict(
        site="MT-O19",
        source="data/snowrecon_us_rank_mt59/layouts.json",
        lots=trim["lots"],
        status="boundary_review (survey)",
        survey_only=True,
        whole_lots_failed=8,
        closest=a["closest"],
        return_short_m=150 - nearest["return_m"],
        vertical_short_m=150 - nearest["vertical_m"],
        trim={
            k: trim[k]
            for k in [
                "removed_m2",
                "return_m",
                "vertical_m",
                "days",
                "requires",
                "site",
                "claim",
            ]
        },
        promote=False,
    )


def bitterroot():
    prior = read(e.ROOT / "docs/bitterroot/index.json")["rows"]
    root = BR[3:]
    return [
        dict(
            lots=r["ids"],
            return_m=r["return_m"],
            drop=r["drop"],
            passed=r["passed"],
            sustained=r["sustained"],
            source="docs/bitterroot/index.json",
        )
        for r in prior
        if root in r["ids"]
    ]


def floors():
    index = prev.decks()
    geo = {
        r["properties"]["parcel"]: sh.geometry.shape(r["geometry"])
        for r in read(e.ROOT / "docs/mt_parcels.geojson")["features"]
    }
    save(W / "br", bitterroot())
    fits = {}
    for s in prev.sites():
        uid = s["id"]
        if uid == BR:
            p = sh.geometry.shape(read(e.ROOT / f"docs/bitterroot/{BR}.json")["plot"])
        elif uid in index:
            p = sh.geometry.shape(index[uid]["geometry"])
        else:
            p = geo[s["lots"][0]]
        f = fits[uid] = old.fit(p)
        print(uid, f["n"], f["r2"], f["floor_m"], flush=True)
    save(W / "fits", fits)


def lpc():
    catalog = read(W / "lpc")
    assert catalog["total"] == len(catalog["items"])
    version = subprocess.check_output([PDAL, "--version"], text=True).splitlines()
    project = read(W / "usgs")["tiles"][0]["url"].split("/Projects/")[1].split("/")[0]
    items = [
        dict(
            url=r["downloadURL"], published=r["publicationDate"], size=r["sizeInBytes"]
        )
        for r in catalog["items"]
    ]
    projects = sorted({r["url"].split("/Projects/")[1].split("/")[0] for r in items})
    assert project not in projects and projects == ["MT_Statewide_Phase6_D24"]
    assert not strict(0, GRID["missing"], [])
    save(
        W / "pointcloud",
        dict(
            pdal=next(v for v in version if v.startswith("pdal ")),
            target=project,
            projects=projects,
            products=items,
            same_project=0,
            usable=0,
            raw_valid=None,
            accepted=False,
            reason="No matching DEM project in TNM. No common control cells or LAZ conversion.",
        ),
    )


def triage():
    OUT.mkdir(exist_ok=True)
    access = read(e.ROOT / "docs/snowrecon_access.json")
    terrain = read(e.ROOT / "docs/snowrecon_terrain.json")
    index = prev.decks()
    fits = read(W / "fits")
    rows = {}
    cards = {}
    for s in prev.sites():
        uid = s["id"]
        f = fits[uid]
        assert f["floor_m"] is None
        travel = n.travel(access, uid)
        lines = cards[uid] = []
        if uid == BR:
            prior = read(W / "br")
            for r in prior:
                lines.append(
                    f"Prior Bitterroot screen · {'+'.join(r['lots'])} failed, return {r['return_m']} m, relief {r['drop']} m."
                )
            ret = prior[0]["return_m"]
        else:
            r = index.get(uid) or terrain[uid]
            ret = r["return_15_25_m"]
            prior = [
                dict(
                    lots=s["lots"],
                    return_m=ret,
                    source=(
                        "docs/snowrecon_us/panhandle/index.json"
                        if uid in index
                        else "docs/snowrecon_terrain.json"
                    ),
                )
            ]
        rows[uid] = dict(
            **s,
            fit=f,
            prior=prior,
            outcome="no_R0_floor",
            vertical_m=None,
            days=None,
            getting_there_km=travel,
        )
        lines.extend(
            [
                f"Rank {s['rank']} · unverified. R0 has {f['n']} of 6 required stations, r² {f['r2']:.5f} (minimum 0.4). Snow floor, supported vertical and capacity unknown. No new lidar.",
                f"Earlier return {ret} m ({ret-150:+} m against 150 m) shown separately.",
                prev.distances(travel),
            ]
        )
    assert len(rows) == 18
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=prev.sites()))
    save(OUT / "sites.json", rows)
    save(OUT / "closure.json", closure())
    save(
        OUT / "handoff.json",
        dict(
            site="MT-O19",
            lots=closure()["lots"],
            action="Survey question only. Can the public overlap be resolved by survey and lot-line adjustment?",
            rule7=False,
            promote=False,
        ),
    )
    cards["MT-O19"] = [
        "Boundary review · survey question only for the original triple. All eight whole-lot alternatives failed. The trimmed comparison requires a survey and lot-line adjustment. No lead handoff."
    ]
    save(W / "lines", cards)


def ledger():
    cov = REF["coverage"]
    result = {}
    for key, status in cov["groups"].items():
        ids = key.split("+")
        assert len(ids) <= 5
        layers = [cov["layers"][i] for i in ids]
        assert all(set(l) == {"pad", "sma", "state"} for l in layers)
        held = [i for i, l in zip(ids, layers) if not prev.permitted(l)]
        assert status == ("boundary_review" if held else "pending_lidar")
        result[key] = dict(status=status, held_lots=held)
    return result


def receipts():
    requests_log = {p.stem: read(p) for p in sorted(W.glob("*.log"))}
    total = read(W / "bytes")
    ancillary = total - sum(r["bytes"] for r in requests_log.values())
    assert 0 <= ancillary and total <= n.LIMIT
    for key, r in requests_log.items():
        if key[:7] in QUADS:
            r["range_start"] = int(key.split("-")[1]) if "-" in key else -r["bytes"]
    return dict(
        start_free=read(W / "start"),
        end_free=rb.disk(),
        df_free_bytes=list(map(int, (W / "disk").read_text().split())),
        bytes_reserved=total,
        limit=n.LIMIT,
        requests=requests_log,
        footprint=dict(bytes=ancillary, dnrc=b.URL, pad=b.PAD, state=b.STATE),
    )


def publish():
    native = read(W / "usgs")
    state = read(W / "state_coverage")
    point = read(W / "pointcloud")
    assert (
        native["sha256"] == GRID["sha256"]
        and native["required"] == state["required"] == 40250618
    )
    assert native["valid"] == state["accepted_cells"] == point["usable"] == 0
    projects = {
        r["attributes"]["ProjectName"]: r["attributes"]
        for r in read(W / "msl")["features"]
    }
    for r in read(W / "quality")["features"]:
        v = r["attributes"]
        projects[v["ProjectName"]].update(v)
    for project, table in state["projects"].items():
        dates = sorted(
            {
                datetime.datetime.utcfromtimestamp(
                    r["attributes"]["AcquisitionDate"] / 1000
                )
                .date()
                .isoformat()
                for r in read(W / "tiles")["features"]
                if (r["attributes"]["ProjName"] or "").startswith(project)
                and r["attributes"]["AcquisitionDate"]
            }
        )
        table["acquisition_dates"] = dates
        for tile in table["tiles"]:
            tile["payload_bytes"] = tile["compressed"] + 1024
    for i, tile in enumerate(native["tiles"]):
        tile["payload_bytes"] = read(W / f"us{i}.tif.log")["bytes"]
    assert all(
        REF["screen"]["lots"][i] == dict(match="no_match", inside=False)
        for i in REF["coverage"]["details"]
    )
    assert all(
        v["status"] in ("boundary_review", "pending_lidar") for v in ledger().values()
    )
    source = dict(
        rule10_checks=dict(
            cadastral="no_match", irs_eo="not run", open_ski_map="not run"
        ),
        id=UID,
        fit=REF["fit"],
        grid=GRID,
        assembly=REF["lots"],
        subset=REF["prior"]["subset_claims"],
        outcome="no_1m_source",
        usable=0,
        required=native["required"],
        usgs=native,
        inventory=projects,
        msl=state,
        lpc=point,
        layouts=ledger(),
        reference="data/snowrecon_us_rank_mt59/sites.json",
        terrain_pass=False,
        rule10="Cadastral no match in #502. IRS EO and OpenSkiMap required before reporting a terrain pass.",
        getting_there_km=REF["getting_there_km"],
    )
    save(OUT / "deerlodge.json", source)
    save(OUT / "sources.json", receipts())
    cards = read(W / "lines")
    lines = cards[UID] = [
        f"Deer Lodge · 0 of {native['required']:,} cells qualified. No usable 1 m source. 464 layouts pending lidar, 159 held for boundary review. No terrain pass.",
        f"USGS · zero valid cells. Montana QL2 · {state['combined']:,} valid cells before controls. Both projects failed the two-area test (±0.5 m vertical and return, same steep class).",
    ]
    for name, table in state["projects"].items():
        for i, c in enumerate(table["controls"], 1):
            delta = c["delta"]
            lines.append(
                f"{name.title()} control {i} · vertical {delta['vert_above_floor_m']:+} m, return {delta['return_m']:+} m, steep class {'unchanged' if c['same_steep'] else 'changed'}."
            )
    lines.extend(
        [
            f"USGS point clouds · all {len(point['products'])} belong to another project. No same-project fill. Improvement and high assessed value on 30147828101010000 are flags only.",
            "Routes, steep share, steep run and avalanche exposure on lidar unknown. Recorded type, swap or deed limits, easements, winter access and sale status unknown.",
        ]
    )
    save(CARD, cards)


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
