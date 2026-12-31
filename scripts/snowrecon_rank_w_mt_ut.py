"""Read-only v20.51 western Montana and Utah layout audit."""

from unittest.mock import patch

import numpy as np
import snowrecon_exposure as e
import snowrecon_mt_fs_blocks as mt
import snowrecon_us_gates as us
from shapely.ops import transform
from snowrecon_mt_fs_blocks import W, n, read, save, sh
from snowrecon_ut_blocks_finish import contact

OUT = n.ROOT / "docs/snowrecon_us/rank-w-mt-ut"
R = read(OUT / "rank6_15.json")["sites"]
scope = {v["id"]: v for v in R if v["rank"] in (11, 13, 14, 19, 22)}
MT = [k for k in scope if k.startswith("MT-")]


def configure():
    mt.IDS = MT
    mt.rows = {k: dict(scope[k], floor_m=None) for k in MT}
    n.WORK = a.WORK = W
    a.guard = n.guard
    a.reserve = n.locked_reserve


a = n.audit


def acquire(k):
    lots, _ = mt.geometry(k)
    job = mt.job_for(k, list(lots))
    # Capture the native-resolution mosaic from the very same windows as #302.
    original = a.reproject
    high = None

    def capture(raw, layer, **kw):
        nonlocal high
        original(raw, layer, **kw)
        if high is None:
            high = np.full(tuple(3 * i for i in layer.shape), np.nan, "float32")
        temp = np.full_like(high, np.nan)
        kw.update(
            dst_transform=kw["dst_transform"] * a.Affine.scale(1 / 3),
            resampling=a.Resampling.nearest,
        )
        original(raw, temp, **kw)
        np.copyto(high, temp, where=np.isnan(high))

    with patch.object(a, "reproject", capture):
        n.download((k, job))
    if high is not None:
        np.save(W / (k + ".native"), high)


def floors():
    for k in mt.IDS:
        p = sh.geometry.shape(read(W / k)[scope[k]["lots"][0]]["geometry"]).centroid
        with patch.object(
            mt.requests.sessions.Session,
            "request",
            side_effect=RuntimeError("offline only"),
        ):
            fit = us.floor(p.y, p.x)
        mt.rows[k]["floor_m"] = fit["floor_m"]
        save(W / (k + ".fit"), dict(fit, lat=p.y, lon=p.x))


def utah(k):
    county = "Weber" if "WEBER" in k else "Iron"
    source = "UT-" + county
    ids = scope[k]["lots"]

    def get(where="1=1", box=None):
        for i, p, _, attrs in n.w.lot_rows(source, where, box):
            yield i, p, str(attrs["OWN_TYPE"]).lower() == "private"

    with patch.object(mt.requests, "get", mt.metered):
        base = {i: p for i, p, _ in get("PARCEL_ID IN ('" + "','".join(ids) + "')")}
        assert sorted(base) == ids
        area = sh.union_all(list(base.values()))
        rows = {}
        for i, p, private in get(box=area.buffer(0.00005).bounds):
            if p.intersects(area):
                if i in rows:
                    private = private and rows[i]["private"]
                    p = sh.union_all([p, sh.geometry.shape(rows[i]["geometry"])])
                rows[i] = {"geometry": sh.geometry.mapping(p), "private": private}
        save(W / k, rows)
        print(k, len(rows))


def reconcile(k):
    county = "Weber" if "WEBER" in k else "Iron"
    data = read(W / k)
    url = n.w.URLS["UT-" + county]
    where = "PARCEL_ID IN ('" + "','".join(data) + "')"
    geometry = {}
    for name, src in [
        ("ugrc", url),
        ("lir", url.replace("/FeatureServer", "_LIR/FeatureServer")),
    ]:
        fields = ["PARCEL_ID"] + (["OWN_TYPE"] if name == "ugrc" else [])
        with patch.object(mt.requests, "get", mt.metered):
            rows = list(n.w.raw(src, fields, where))
        out = {}
        for i, v in data.items():
            pieces = [p for f, p in rows if f["PARCEL_ID"] == i]
            shape = sh.geometry.shape(v["geometry"])
            union = sh.union_all(pieces)
            if name == "ugrc":
                assert pieces
                v["geometry"] = sh.geometry.mapping(union)
                v["private"] = all(
                    str(f["OWN_TYPE"]).lower() == "private"
                    for f, p in rows
                    if f["PARCEL_ID"] == i
                )
            else:
                geometry[i] = sh.geometry.mapping(union)
            out[i] = {
                "records": len(pieces),
                "same_geometry": shape.equals(union),
                "symmetric_difference_m2": transform(
                    mt.edge.xy, shape.symmetric_difference(union)
                ).area,
                "parts": len(sh.get_parts(union)),
                "unique_geometries": len({p.normalize().wkb for p in pieces}),
            }
        save(W / (k + "." + name), out)
    save(W / (k + ".county"), geometry)
    save(W / k, data)


def ut_sources(k):
    import snowrecon_ut_blocks_finish as u

    data = read(W / k)
    area = sh.union_all([sh.geometry.shape(v["geometry"]) for v in data.values()])
    box = ",".join(map(str, area.buffer(0.0002).bounds))
    index = mt.metered(
        u.UT + "/query",
        params={
            "geometry": box,
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "TILE,PATH,EXT,TILE_INDEX",
            "outSR": 4326,
            "f": "geojson",
        },
        timeout=35,
    ).json()
    assert not index.get("exceededTransferLimit")
    save(
        W / (k + ".tiles"),
        sorted(
            {
                v["properties"]["TILE_INDEX"]
                for v in index["features"]
                if "DEM" in str(v["properties"]["PATH"])
            }
        ),
    )
    a.WORK = W
    a.guard = n.guard
    a.reserve = n.locked_reserve
    a.metadata(n.row(k, area))
    print(k, read(W / (k + ".tiles")), len(read(W / (k + ".json"))))


def pad():
    from snowrecon_dd_west import PAD_URLS

    n.guard()
    with mt.GET(PAD_URLS["UT"], stream=True, timeout=60) as r:
        r.raise_for_status()
        with (W / "UT.zip").open("wb") as f:
            for chunk in r.iter_content(262144):
                n.guard()
                n.locked_reserve(len(chunk))
                f.write(chunk)


def gateway(tx, urls):
    a.guard = n.guard
    a.reserve = n.locked_reserve
    with a.ThreadingHTTPServer(("127.0.0.1", 0), a.Meter) as s:
        s.urls = {e.path(url): url for url in urls}
        s.sizes, s.failure = {}, None
        tx.send(s.server_port)
        s.serve_forever()


def mosaic(k):
    if k.startswith("UT"):
        g = sh.union_all(
            [sh.geometry.shape(v["geometry"]) for v in read(W / k).values()]
        )
    else:
        g = transform(mt.edge.ll, sh.union_all(list(mt.geometry(k)[0].values())))
    epsg, p, _ = a.route.project(n.row(k, g))
    x, y, X, Y = bounds = [
        int(f(v / 3)) * 3
        for f, v in zip([np.floor, np.floor, np.ceil, np.ceil], p.buffer(500).bounds)
    ]
    grids = {
        step: np.full(((Y - y) // step, (X - x) // step), np.nan, "float32")
        for step in (1, 3)
    }
    urls = sorted(
        read(W / (k + ".json")),
        key=lambda u: ("one_meter" in u, "FlamingGorge" not in u, u),
    )
    ctx = e.get_context("spawn")
    rx, tx = ctx.Pipe(False)
    proc = ctx.Process(target=gateway, args=(tx, urls))
    proc.start()
    log = []
    try:
        assert rx.poll(60)
        port = rx.recv()
        for url in urls:
            n.guard()
            rec = {"url": url}
            log.append(rec)
            with (
                a.rio.Env(
                    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                    GDAL_HTTP_MAX_RETRY="0",
                    GDAL_CACHEMAX=64000000,
                ),
                a.rio.open(f"/vsicurl/http://127.0.0.1:{port}" + e.path(url)) as src,
            ):
                rec["cog"] = src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
                assert all(abs(r - 1) < 0.001 for r in src.res)
                win = src.window(*e.transform_bounds(epsg, src.crs, *bounds))
                l, b = (
                    max(0, int(np.floor(win.col_off))),
                    max(0, int(np.floor(win.row_off))),
                )
                r, d = (
                    min(src.width, int(np.ceil(win.col_off + win.width))),
                    min(src.height, int(np.ceil(win.row_off + win.height))),
                )
                if r <= l or d <= b:
                    continue
                window = a.rio.windows.Window(l, b, r - l, d - b)
                rec.update(window=list(window.flatten()), crs=str(src.crs))
                window_data = src.read(1, window=window, masked=True)
                raw = window_data.filled(np.nan)
                if not rec["cog"]:
                    # Native window only. Verify that lossless COG encoding leaves every pixel intact.
                    import snowrecon_nv_mt_lidar_floor as nv

                    path = W / "window.tif"
                    with a.rio.open(
                        path,
                        "w",
                        driver="GTiff",
                        width=r - l,
                        height=d - b,
                        count=1,
                        dtype=raw.dtype,
                        nodata=src.nodata,
                        crs=src.crs,
                        transform=src.window_transform(window),
                    ) as ds:
                        ds.write(window_data.data, 1)
                    rec["native"], rec["encoded"] = nv.convert(
                        path, W / "window.cog.tif"
                    )
                for step, z in grids.items():
                    temp = np.full_like(z, np.nan)
                    e.reproject(
                        raw,
                        temp,
                        src_transform=src.window_transform(window),
                        src_crs=src.crs,
                        dst_crs=epsg,
                        dst_transform=a.Affine(step, 0, x, 0, -step, Y),
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        resampling=a.Resampling.nearest
                        if step == 1
                        else a.Resampling.bilinear,
                    )
                    fill = np.isnan(z) & np.isfinite(temp)
                    rec[f"added_{step}m"] = int(fill.sum())
                    np.copyto(z, temp, where=fill)
                print(
                    k,
                    url.split("/")[-1],
                    rec["added_1m"],
                    (W / "bytes").read_text(),
                    flush=True,
                )
            save(W / (k + ".progress"), log)
    finally:
        proc.terminate()
        proc.join()
    for step, z in grids.items():
        np.save(W / (k + f".grid{step}"), z)
    save(W / (k + ".dem"), {"bounds": bounds, "epsg": epsg, "windows": log})


def roads():
    for code in ("49005", "49057", "49025", "49021"):
        f = W / f"tl_2025_{code}_roads.zip"
        if not f.exists():
            r = mt.metered(
                "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + f.name,
                timeout=40,
            )
            print(code, r.status_code)
            if r.ok:
                f.write_bytes(r.content)


def ut_plan():
    import snowrecon_fs_edge_ornvut as west

    west.W = W
    fee, forest, tribal = west.layers("ut")
    for k, row in scope.items():
        if not k.startswith("UT-"):
            continue
        data = read(W / k)
        county = read(W / (k + ".county"))
        raw = {
            i: transform(mt.edge.xy, sh.geometry.shape(v["geometry"]))
            for i, v in data.items()
        }
        extent = sh.union_all(list(raw.values())).envelope.buffer(100)
        nf = mt.edge.clip(forest, extent)
        public = mt.edge.clip(fee, extent)
        lots = {}
        ledger = {}
        for i, p in raw.items():
            o = n.ob.overlap(p, p.intersection(public))
            if o:
                o["bounds_5070"] = o.pop("bounds_utm12")
            reason = "parent" if i in row["lots"] else "class only"
            if not data[i]["private"]:
                reason = "not private"
            elif len(tribal.query(p, predicate="intersects")):
                reason = "tribal"
            elif o and o["status"] != "strip":
                reason = "boundary review"
            elif sh.geometry.shape(county[i]).is_empty:
                reason = "county record missing"
            else:
                lots[i] = mt.edge.polygon(p.difference(public))
            ledger[i] = {"reason": reason, "overlap": o, "area_m2": p.area}
        graph = {
            i: {j for j in lots if i != j and contact(p, lots[j])["connected"]}
            for i, p in lots.items()
        }
        groups = sorted(
            n.ob.groups(graph, set(row["lots"]) & set(lots)),
            key=lambda ids: (len(ids), ids),
        )
        plans = {
            n.key(ids): {
                "connected": sh.union_all([lots[i] for i in ids]).geom_type == "Polygon"
            }
            for ids in groups
        }
        save(W / (k + ".plan"), {"neighbours": ledger, "layouts": plans})
        save(
            W / (k + ".geom"),
            {"nf": nf.wkb_hex, "lots": {i: p.wkb_hex for i, p in lots.items()}},
        )
        print(k, len(plans), [(i, v["reason"]) for i, v in ledger.items()])


def crop(k, p, step, margin=15):
    first = k == "MT-O64"
    info = read(W / (k + (".info" if first else ".dem")))
    x, _y, _X, Y = info["bounds"]
    z = np.load(
        W / (k + (".native.npy" if first else f".grid{step}.npy")), mmap_mode="r"
    )
    t = a.Affine(step, 0, x, 0, -step, Y)
    left, bottom, right, top = p.buffer(margin).bounds
    i, j = map(int, (~t) * (left, top))
    r, s = map(int, (~t) * (right, bottom))
    assert min(i, j) >= 0 and r < z.shape[1] and s < z.shape[0]
    return z[j : s + 1, i : r + 1], t * a.Affine.translation(i, j)


def prior(k):
    import gzip
    import json

    with gzip.open(e.DOC / "owner-blocks/west/ut/ledger.json.gz") as f:
        data = json.load(f)
    return {
        n.key(v["lots"]): v["reason"]
        for v in data["layouts"]
        if v["cluster"].endswith("-" + scope[k]["lots"][0])
    }


def measure(k):
    is_ut = k.startswith("UT")
    row = scope[k]
    plan = read(W / (k + ".plan"))
    lots, nf = mt.geometry(k)
    if is_ut:
        existing = prior(k)
        fit = next(
            v
            for v in read(e.D / "snowrecon_us_lidar_blocks_wywaut.json")[
                "sites"
            ].values()
            if v.get("measured_id") == k
        )
        floor = fit["floor_m"]
        n.county_shapes()
        with patch.object(n.w, "CACHE", W):
            roads = mt.road_network(k)
    else:
        existing = {}
        floor = read(W / (k + ".fit"))["floor_m"]
        roads = mt.road_network(k)
    mt.rows[k] = dict(row, floor_m=floor)
    high = {}
    for i, q in lots.items():
        job = mt.job_for(k, [i])
        code, p, inv = a.route.project(job)
        info = read(W / (k + (".info" if k == "MT-O64" else ".dem")))
        assert code == info["epsg"]
        z, t = crop(k, p, 1)
        m = a.geometry_mask([p], z.shape, t, invert=True)
        missing = int((m & ~np.isfinite(z)).sum())
        gap = None if nf.is_empty else q.distance(nf)
        v = high[i] = {
            "missing": missing,
            "cells": int(m.sum()),
            "forest_m": gap,
            "high": None,
            "road_m": p.distance(roads) if roads is not None else None,
        }
        if gap is not None and gap <= 5:
            band = transform(
                n.w.projector(job["lon"])[0], transform(mt.edge.ll, nf.buffer(5))
            )
            test = m & a.geometry_mask([band], z.shape, t, invert=True)
            v.update(
                band_cells=int(test.sum()),
                band_missing=int((test & ~np.isfinite(z)).sum()),
            )
            cells = np.flatnonzero(test & np.isfinite(z))
            for j in cells[np.argsort(-z.flat[cells], kind="stable")]:
                y, x = divmod(int(j), z.shape[1])
                ll = inv(*(t * (x + 0.5, y + 0.5)))
                point = sh.Point(mt.edge.xy(*ll))
                if q.covers(point) and point.distance(nf) <= 5:
                    v["high"] = {
                        "elevation_m": float(z.flat[j]),
                        "forest_m": point.distance(nf),
                        "lon": ll[0],
                        "lat": ll[1],
                    }
                    break
    save(W / (k + ".high"), high)
    print(k, len(high), "lot coverage checks", flush=True)
    claims = read(n.CLAIMS)
    results = {}
    for key, layout in plan["layouts"].items():
        ids = key.split("+")
        result = results[key] = {"missing_cells": sum(high[i]["missing"] for i in ids)}
        if key in existing or key in claims:
            result.update(
                status="prior",
                reason=existing.get(key, "existing claim"),
                source="owner-blocks/west/ut/ledger.json.gz"
                if key in existing
                else "data/snowrecon_us_lidar_claims.json",
            )
            continue
        if not layout["connected"]:
            result.update(status="disconnected")
            continue
        if result["missing_cells"]:
            result.update(status="pending_lidar")
            continue
        if len(ids) > 3:
            result.update(status="reserve")
            continue
        if roads is None:
            result.update(status="pending_roads")
            continue
        job = mt.job_for(k, ids)
        _, p, inv = a.route.project(job)
        z, t = crop(k, p, 3)
        mask = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        gaps = int((mask & ~np.isfinite(z)).sum())
        if gaps:
            result.update(status="pending_buffer", missing_3m=gaps)
            continue
        descent = a.route.descent
        classify = a.classify

        def line(edges, z, slope, h, descent=descent):
            return descent(edges, z, slope, -np.inf if h is None else h)

        def assess(v, classify=classify):
            return "unverified" if v["tier"] == "unverified" else classify(v)

        with (
            patch.object(
                n, "window", lambda job, z=z, t=t: ((z.astype(float), t), [k])
            ),
            patch.object(a.route, "descent", line),
            patch.object(a, "classify", assess),
        ):
            mt.run((k, key))
        record = read(W / (key + ".result"))
        if floor is None:
            record.update(floor_status="unverified")
        path = read(W / (key + ".paths"))["return_line"]
        raw, tr = crop(k, p, 1, 100)
        m = a.geometry_mask([p], raw.shape, tr, invert=True)
        record["native"] = e.sustained(raw, m, 1)
        if path:
            g = transform(n.w.projector(job["lon"])[0], sh.LineString(path))
            record["exposure"] = e.exposure(raw, tr, m, g)
        result.update(record)
    save(W / (k + ".results"), results)


def contacts(k):
    d = read(W / k)
    ids = scope[k]["lots"]
    plan = read(W / (k + ".plan"))
    county = read(W / (k + ".county")) if k.startswith("UT-") else {}

    def relations(geo, i):
        p = transform(mt.edge.xy, sh.geometry.shape(geo[i]))
        out = {}
        for j in ids:
            if i == j:
                continue
            q = transform(mt.edge.xy, sh.geometry.shape(geo[j]))
            if p.intersects(q):
                c = contact(p, q)
                c["type"] = (
                    "overlap"
                    if c["overlap_m2"]
                    else "edge"
                    if c["shared_m"]
                    else "corner"
                )
                out[j] = c
        return out

    shapes = {i: v["geometry"] for i, v in d.items()}
    for i, r in plan["neighbours"].items():
        r["contacts"] = relations(shapes, i)
        r.pop("contact", None)
        assert i in ids or r["contacts"]
        r["class"] = "private" if d[i]["private"] else "public or unverified"
        if county:
            r["county_contacts"] = relations(county, i)
            r["block"] = None
            if (
                i not in ids
                and r["reason"] == "class only"
                and not any(v["connected"] for v in r["contacts"].values())
            ):
                r["reason"] = "corner only at parent"
        else:
            r["block"] = k if r.pop("same_owner") else None
            r.pop("private", None)
    return plan["neighbours"]


def best(rows, parents, high, require_edge=True):
    def eligible(key, v):
        return (
            set(parents) <= set(key.split("+"))
            and v["status"] == "measured"
            and v["assessment"] in ("pass", "steep terrain review")
            and v["cat_hits"] == v["return_hits"] == 0
            and v["road_link"]["connected"]
            and (
                not require_edge
                or any(
                    high[i]["high"] and not high[i]["band_missing"]
                    for i in key.split("+")
                )
            )
        )

    return min(
        (key for key, v in rows.items() if eligible(key, v)),
        key=lambda key: (key.count("+"), -rows[key]["return_m"], key),
        default=None,
    )


def publish():
    # Refuse to write cards for a subset after an interrupted acquisition.
    for k in scope:
        layouts = read(W / (k + ".plan"))["layouts"]
        if layouts.keys() != read(W / (k + ".results")).keys():
            raise ValueError("Incomplete layout ledger for " + k)
        if k != "MT-O64":
            mosaic_urls = {w["url"] for w in read(W / (k + ".dem"))["windows"]}
            if mosaic_urls != set(read(W / (k + ".json"))):
                raise ValueError("Incomplete DEM inventory for " + k)
    cards = {}
    handoff = {}
    data = read(n.ROOT / "docs/snowrecon_access.json")
    prior_path = "data/snowrecon_us_lidar_pending_west.json"
    for k, row in scope.items():
        ut = k.startswith("UT-")
        parent = n.key(row["lots"])
        adj = contacts(k)
        if ut:
            for name in ("ugrc", "lir"):
                for i, check in read(W / (k + "." + name)).items():
                    adj[i][name] = check
        high = read(W / (k + ".high"))
        results = read(W / (k + ".results"))
        for key, v in results.items():
            if v["status"] == "measured":
                v["traces"] = read(W / (key + ".paths"))
        edge_layout = best(results, row["lots"], high)
        winner = edge_layout or best(results, row["lots"], high, require_edge=False)
        prior_row = next(
            (v for v in read(n.ROOT / prior_path)["rows"] if v["id"] == k), None
        )
        strips = {i: v["overlap"] for i, v in adj.items() if v.get("overlap")}
        cells = sum(high[i]["cells"] for i in row["lots"] if i in high)
        gaps = sum(high[i]["missing"] for i in row["lots"] if i in high)
        counts = dict(mt.Counter(r["status"] for r in results.values()))
        lines = [
            f"US #{row['rank']} · layout review · pending",
            f"{len(adj) - len(row['lots'])} adjoining lots. "
            + (
                "Utah ownership unverified. County class only."
                if ut
                else f"Connected same-owner additions after exclusions · {sum(v['reason'] == 'eligible' for v in adj.values())}. R0 floor unverified."
            ),
        ]
        if cells:
            lines.append(
                f"Parent · {gaps:,} of {cells:,} private 1 m cells missing."
                if gaps
                else f"Parent · all {cells:,} private 1 m cells covered. Prior layout retained."
            )
        if ut:
            baseline = prior_row["baseline"]
            lines.append(
                f"Earlier screen · {baseline['above_floor_m']} m above floor, {baseline['return_m']} m return. Parent lidar claim remains unresolved."
            )
        for i, o in strips.items():
            lines.append(
                f"{i} · {o['max_depth_m']} m public overlap depth, {o['area_m2']} m². "
                + (
                    "Strip removed."
                    if o["status"] == "strip"
                    else "Boundary review, excluded."
                )
            )
        for i, v in high.items():
            if v.get("band_cells"):
                text = f"{i} · {v['band_missing']} of {v['band_cells']} forest-edge cells missing."
                if v["high"]:
                    text += f" Highest observed {v['high']['elevation_m']} m, {v['high']['forest_m']} m from forest."
                lines.append(text)
        if not any(v.get("band_cells") for v in high.values()):
            nearest = min(
                (v["forest_m"] for v in high.values() if v["forest_m"] is not None),
                default=None,
            )
            lines.append(
                "No eligible high cell within 5 m of mapped national forest."
                + (
                    f" Closest eligible boundary · {nearest} m."
                    if nearest is not None
                    else ""
                )
            )
        measured = [(key, v) for key, v in results.items() if v["status"] == "measured"]
        lines.append(
            f"{len(results)} layouts logged · {len(measured)} new route checks. No verified improvement."
        )
        for key, v in sorted(
            measured, key=lambda p: (p[0] != winner, p[0].count("+"), -p[1]["return_m"])
        )[:2]:
            lines.append(
                f"{key} · {'discretion · ' if v['assessment'] == 'discretion' else 'terrain gates missed · ' if v['assessment'] == 'fail' else ''}{v['gates']['vertical']['value']} m relief, {v['return_m']} m return ({v['gates']['intermediate']['margin']:+} m vs 150 m). {v['pct_35p']}% above 35°, longest run {v['steep_max_run_m']} m. "
                + (
                    f"Exposure above return {v['exposure']['area_m2']} m²."
                    if "exposure" in v
                    else "No mapped return."
                )
                + (
                    f" Capacity {v['days']} days vs {v['gates']['capacity']['threshold']} required."
                    if v["gates"]["capacity"]["pass"] is False
                    else ""
                )
            )
        if winner:
            v = results[winner]
            lines.insert(
                2,
                f"Terrain comparison only · {winner}. {v['vertical_m']} m above floor, {v['return_m']} m return, {v['days']} days. Verify repeated parcel IDs, ownership, resort status and access before considering this layout.",
            )
        if ut:
            lines.append(
                f"{counts.get('prior', 0)} prior lot sets cited without rerunning their routes. No Utah ownership match assumed."
            )
            for v in results.values():
                if v["status"] == "measured":
                    v["terrain_assessment"] = v.pop("assessment")
                    v["assessment"] = "unverified"

        cards[k] = {"tab": row["tab"], "lines": lines}
        gaps_before = {
            "contacts": "gap: exact edges and corners",
            "layouts": "gap: forest corner and extensions",
            "parent_1m": "gap: "
            + ("incomplete coverage in " + prior_path if ut else "legacy terrain only"),
            "best_1m": "gap: exact alternatives",
            "exposure": "gap: native return exposure",
            "margins": "gap: lidar shortfalls",
        }
        additions = sorted(
            {i for key, v in measured for i in key.split("+") if i not in row["lots"]}
        )
        handoff[k] = {
            "parent": parent,
            "added_lots": additions,
            "terrain_only": winner,
            "added_to_best": sorted(set(winner.split("+")) - set(row["lots"]))
            if winner
            else [],
            "terrain_candidates": [
                key
                for key, v in measured
                if v.get("terrain_assessment") in ("pass", "steep terrain review")
            ],
            "near_misses": {
                key: v["shortfall"] for key, v in measured if v.get("shortfall")
            },
            "review": ["rule 7", "rule 9", "rule 10"] if additions else [],
            "lead": False,
        }
        site = dict(
            **row,
            outcome="pending",
            before=gaps_before,
            contacts=adj,
            terrain_by_lot=high,
            layouts=results,
            counts=counts,
            parent=parent,
            best=winner,
            forest_layout=edge_layout,
            comparison_status="terrain only, title and resort screen unresolved"
            if winner
            else "no verified improvement",
            travel_km=n.travel(data, k),
            dem=read(W / (k + (".info" if k == "MT-O64" else ".dem"))),
        )
        if ut:
            site.update(
                floor_m=prior_row["baseline"]["floor_m"],
                ugrc_excluded=read(W / (k + ".tiles")),
                previous_layouts=prior(k),
                baseline=prior_row["baseline"],
                claim=read(n.CLAIMS)[parent],
            )
        else:
            site.update(fit=read(W / (k + ".fit")))
        save(OUT / (k + ".json"), site)
    save(OUT / "cards.json", cards)
    save(OUT / "handoff.json", handoff)


def main():
    import argparse
    import os
    import subprocess

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("contacts", "mosaic", "measure", "publish"))
    phase = parser.parse_args().phase
    if not os.getenv("SNOW_NEIGHBOUR_WORK"):
        parser.error("Set SNOW_NEIGHBOUR_WORK to a dedicated scratch folder")
    configure()
    n.guard()
    if phase == "contacts":
        W.mkdir(parents=True, exist_ok=True)
        if (W / "bytes").exists():
            raise RuntimeError("Use fresh scratch")
        (W / "start").write_bytes(subprocess.check_output(["df", "-k", "."]))
        mt.collect()
        mt.overlay()
        mt.plans()
        floors()
        for k in scope:
            if k not in MT:
                utah(k)
                reconcile(k)
                ut_sources(k)
        pad()
        ut_plan()
        roads()
    elif phase == "mosaic":
        for k in scope:
            if k == "MT-O64":
                acquire(k)
                continue
            if k in MT:
                a.metadata(mt.job_for(k, list(mt.geometry(k)[0])))
            mosaic(k)
    elif phase == "measure":
        for k in scope:
            measure(k)
    else:
        publish()
        disk = lambda line: int(line.decode().splitlines()[1].split()[3])
        save(
            OUT / "budget.json",
            {
                "start_free_kib": disk((W / "start").read_bytes()),
                "end_free_kib": disk(subprocess.check_output(["df", "-k", "."])),
                "reserved_bytes": int((W / "bytes").read_text()),
                "county_query_allowance": 32 * 2**20,
                "limit": 2**31,
            },
        )


if __name__ == "__main__":
    main()
