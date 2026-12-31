"""Audit existing OR control footprints and WA gaps against #427."""

import os, subprocess, json, gzip
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import snowrecon_or3_lidar as o
from snowrecon_or3_lidar import e, n, f, rio, np, sh, read, save, ROOT, PUBLIC

PIN = "2d839a36f8b33ba8920164eaa200a0de4c753bff"
WA = [
    "FSE-289-WA-A5A35121B8C52BC3",
    "FSE-309-WA-180C68A6D254C193",
    "OBW-WA-50790BC445CDA389",
    "OBW-WA-1FC4FB98C61C6AB4",
    "OBW-WA-613EC6131BD6F28D",
]
W = Path(os.getenv("WA42_WORK", "/tmp/wa42"))
OUT = ROOT / "data/snowrecon_us_or3_wa"


def pinned(name):
    raw = subprocess.check_output(["git", "show", PIN + ":" + name])
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def init():
    e.guard()
    W.mkdir(exist_ok=True, parents=True)
    e.WORK = f.W = o.W = W


def cards():
    for i, side in enumerate(["south", "north"]):
        yield next(
            x
            for x in pinned("docs/snowrecon_us/fs-edge/wa-" + side + ".json")["rows"]
            if x["snowrecon_id"] == WA[i]
        )


def ledger():
    claims = pinned("data/snowrecon_us_lidar_claims.json")
    return {v["id"]: dict(key=k, status=v["status"]) for k, v in claims.items() if v.get("id") in WA}


def catalog():
    init()
    print(ledger())
    assert [ledger()[i]["status"] for i in WA] == [
        "pending_retry",
        "pending_lidar",
        "pending_retry",
        "confirmed_with_steep_review",
        "confirmed_with_steep_review",
    ]
    jobs = {"dnr": ("https://lidarportal.dnr.wa.gov/query",)}
    for i, r in enumerate(cards()):
        box = sh.geometry.shape(r["geometry"]).buffer(0.003).bounds
        jobs["cat" + str(i)] = (
            e.TNM,
            dict(
                bbox=",".join(map(str, box)), datasets="Digital Elevation Model (DEM) 1 meter", max=100
            ),
        )
    rows = [
        r
        for r in read(PUBLIC / "warners-east-cascades/index.json")["rows"]
        if r["snowrecon_id"].startswith("WEC-41")
    ]
    for county in set(r["county"] for r in rows):
        box = sh.union_all(
            [sh.geometry.shape(r["geometry"]) for r in rows if r["county"] == county]
        ).bounds
        jobs[county] = (
            e.TNM,
            dict(
                bbox=",".join(map(str, box)), datasets="Digital Elevation Model (DEM) 1 meter", max=500
            ),
        )
    with ThreadPoolExecutor(5) as pool:
        for job in [pool.submit(e.get, k, *args) for k, args in jobs.items()]:
            job.result()


def native(url, targets):
    # Process one whole tile at a time. Keep the lossless COG in GDAL's memory filesystem.
    from rasterio.io import MemoryFile

    path = W / url.split("/")[-1]
    _, size, etag = o.request(url, 0, 4095)
    print(path.name, size, flush=True)
    if int((W / "meter").read_text()) + size > 2**31:
        raise RuntimeError("meter")
    if e.guard() - size < 5 * 2**30:
        raise RuntimeError("disk guard")
    step = 8 * 2**20

    def chunk(i):
        data, total, tag = o.request(url, i, min(i + step, size) - 1)
        assert total == size and tag == etag
        with path.open("r+b") as stream:
            stream.seek(i)
            stream.write(data)

    path.touch()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(chunk, range(0, size, step)))
    assert path.stat().st_size == size
    with MemoryFile() as mem, rio.Env(CPL_TMPDIR="/vsimem"):
        left, right = f.convert(path, mem.name)
        save(path.with_suffix(".proof"), dict(url=url, bytes=size, native=left, local=right))
        path.unlink()
        for key, g in targets.items():
            f.mosaic(key, g, [(path.stem, mem.name)])


def wa_grid(i):
    init()
    row = list(cards())[i] if i < 2 else pierce()
    url = (
        e.load("cat" + str(i))["items"][0]["downloadURL"]
        if i < 2
        else read(ROOT / "data/snowrecon_us_or_blocks_lidar.json")["records"][WA[2]]["dem"]["products"][
            0
        ]
    )
    native(url, {WA[i]: sh.geometry.shape(row["geometry"])})


def measure(r, key):
    meta = read(W / (key + ".info"))
    a, b, c, d = meta["bounds"]
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.load(W / (key + ".npy")).astype(float)
    p = n.audit.route.project(r)[1]
    mask = n.audit.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    missing = int((mask & ~np.isfinite(z)).sum())
    print(key, int(mask.sum()), missing, flush=True)
    res = f.evaluate(r, (z, t))
    res.update(grid=meta, missing=missing, required_cells=int(mask.sum()))
    save(W / (key + ".result"), res)
    print(key, res.get("assessment"), res.get("return_m"), flush=True)


def pierce():
    import snowrecon_or_blocks_lidar as old

    x = old.layouts("WA")[WA[2]]
    cluster = next(c for c in old.ledger("WA")["clusters"] if c["key"] == x["cluster"])
    url = read(old.ob.OUT / "sources.json")[cluster["source"]]["url"]
    field = old.ob.KEYS["WA"]
    p = x["lots"][0]
    assert len(x["lots"]) == 1 and not cluster["lots"][p]["strip"]
    e.get(
        "pierce",
        url + "/query",
        dict(
            where=f"{field}='{p}'",
            geometry=",".join(map(str, cluster["query_bbox"])),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            outFields=field,
            returnGeometry="true",
            outSR=4326,
            f="geojson",
        ),
    )
    (feature,) = e.load("pierce")["features"]
    g = sh.make_valid(sh.geometry.shape(feature["geometry"]))
    r = x["result"]
    assert abs(g.centroid.x - r["lon"]) < 1e-6 and abs(g.centroid.y - r["lat"]) < 1e-6
    return dict(r, geometry=sh.geometry.mapping(g))


def candidates():
    for r in read(PUBLIC / "warners-east-cascades/index.json")["rows"]:
        if r["snowrecon_id"].startswith("WEC-41"):
            yield r


def dog_query():
    for i, r in enumerate(candidates()):
        if r["county"] != "Lake":
            continue
        box = sh.geometry.shape(r["geometry"]).bounds
        e.get(
            f"q{i}",
            o.DTM.replace("/Lidar/", "/lidar/") + "/query",
            dict(
                f="json",
                where="Category = 1",
                outFields="Name,ZOrder",
                geometry=",".join(map(str, box)),
                inSR=4326,
                geometryType="esriGeometryEnvelope",
                returnGeometry="false",
                spatialRel="esriSpatialRelIntersects",
            ),
        )
        print(i, [a["attributes"]["Name"] for a in e.load(f"q{i}")["features"]])


def lewis():
    init()
    r = next(cards())
    native(e.load("cat0")["items"][1]["downloadURL"], {"western": sh.geometry.shape(r["geometry"])})
    measure(r, "western")


def single_tile(r):
    g = sh.geometry.shape(r["geometry"]).buffer(0.001)
    return [
        x["downloadURL"]
        for x in e.load(r["county"])["items"]
        if sh.box(*[x["boundingBox"][k] for k in ["minX", "minY", "maxX", "maxY"]]).contains(g)
    ]


def control_grid():
    init()
    r = next(v for v in candidates() if v["snowrecon_id"] == "WEC-41037-38S21E000000601")
    print(r["snowrecon_id"], single_tile(r))
    native(single_tile(r)[0], {"control": sh.geometry.shape(r["geometry"])})


def export(key, meta):
    from rasterio.warp import transform_bounds, reproject, Resampling
    import math

    a, b, c, d = meta["bounds"]
    l, s, r, u = transform_bounds(meta["epsg"], 6557, a, b, c, d)
    x, y = math.floor(l / 3) * 3, math.floor(s / 3) * 3
    w, h = math.ceil((r - x) / 3), math.ceil((u - y) / 3)
    params = dict(
        bbox=",".join(map(str, [x, y, x + w * 3, y + h * 3])),
        bboxSR=6557,
        imageSR=6557,
        format="tiff",
        pixelType="F32",
        size=f"{w},{h}",
        compression="LZ77",
        f="image",
    )
    e.get(key, o.DTM.replace("/Lidar/", "/lidar/") + "/exportImage", params, limit=60000000)
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.empty(((d - b) // 3, (c - a) // 3), dtype="float32")
    with rio.open(W / key) as src:
        assert src.crs.to_epsg() == 6557 and src.res == (3, 3)
        reproject(
            src.read(1, masked=True).filled(np.nan) * 0.3048,
            z,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=t,
            dst_crs=meta["epsg"],
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    return z, t


def calibration():
    import snowrecon_lidar_idwanv as prior

    init()
    r = next(v for v in candidates() if v["snowrecon_id"] == "WEC-41037-38S21E000000601")
    state, t = export("lakeDTM", e.load("control.info"))
    native_grid = np.load(W / "control.npy")
    mask = n.audit.geometry_mask([n.audit.route.project(r)[1].buffer(5)], state.shape, t, invert=True)
    print([(int(mask.sum()), int((mask & ~np.isfinite(x)).sum())) for x in [native_grid, state]])
    # Lake has no snow fit. Compare relief with the same measured lower datum, never issue a floor or tier.
    assert all(np.isfinite(z[mask]).all() for z in (native_grid, state))
    datum = min(float(z[mask].min()) for z in (native_grid, state))

    def metrics(z):
        v = prior.measure(dict(r, floor_m=datum), z.astype(float), t)
        return {k: v[k] for k in ("vert_above_floor_m", "return_m", "steep_max_run_m")}

    ref, alt = map(metrics, [native_grid, state])
    rec = dict(id=r["snowrecon_id"], lower_datum_m=datum, native=ref, dogami=alt, **e.compare(ref, alt))
    print(rec)
    save(W / "control.result", rec)


def sycan():
    init()
    r = next(v for v in candidates() if v["snowrecon_id"] == "WEC-41037-38S21E000000601")
    save(W / "first.info", e.load("control.info"))
    native(single_tile(r)[1], {"control": sh.geometry.shape(r["geometry"])})
    calibration()


def controls():
    pair = read(o.OUT / "sources.json")["controls"] + [read(W / "control.result")]
    assert e.accepted(pair)
    return pair


def land():
    init()
    controls()
    o.parcels()
    o.geometry()
    g = {k: sh.geometry.shape(v["geometry"]) for k, v in e.load("private").items()}
    print(n.w.CACHE, n.roads(sh.union_all(list(g.values())), g[o.LOTS[3]].centroid.x) is not None)
    for k, v in g.items():
        print(k, n.audit.route.project(n.row(k, v))[1].bounds)


def orgrid():
    init()
    controls()
    meta = read(o.OUT / "results.json")["oregon"]["grid"]
    a, b, c, d = meta["bounds"]
    g = sh.union_all([sh.geometry.shape(v["geometry"]) for v in e.load("private").values()])
    geom = n.audit.route.project(n.row("OR", g))[1].buffer(150)
    work = []
    step = 1800
    for x in range(a, c, step):
        for y in range(b, d, step):
            bounds = (x, y, min(c, x + step), min(d, y + step))
            if sh.box(*bounds).intersects(geom):
                work.append(bounds)

    def fetch(box):
        x, y, X, Y = box
        key = f"dog{x}_{y}"
        dest = W / (key + ".npy")
        if dest.exists():
            return
        for attempt in range(3):
            name = key + "_" + str(attempt)
            try:
                z, t = export(name, dict(epsg=32610, bounds=[x - 9, y - 9, X + 9, Y + 9]))
            except rio.errors.RasterioIOError:
                continue
            np.save(dest, z[3:-3, 3:-3])
            (W / name).unlink()
            return
        print("missing", key)

    target = n.audit.route.project(
        n.row(o.OR, sh.geometry.shape(e.load("private")[o.LOTS[3]]["geometry"]))
    )[1].centroid
    work.sort(key=lambda b: sh.box(*b).distance(target))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, work))
    z = np.full(((d - b) // 3, (c - a) // 3), np.nan, dtype="float32")
    for x, y, X, Y in work:
        path = W / f"dog{x}_{y}.npy"
        if path.exists():
            z[(d - Y) // 3 : (d - y) // 3, (x - a) // 3 : (X - a) // 3] = np.load(path)
    np.save(W / "OR.npy", z)


def score():
    init()
    controls()
    from math import floor, ceil

    data = read(o.OUT / "results.json")["oregon"]
    geo = {k: sh.geometry.shape(v["geometry"]) for k, v in e.load("private").items()}
    region = sh.union_all(list(geo.values()))
    roads = n.roads(region, region.centroid.x)
    assert roads is not None
    a, b, c, d = data["grid"]["bounds"]
    mosaic = np.load(W / "OR.npy", mmap_mode="r")
    for key in sorted(data["layouts"], key=lambda k: (k != o.LOTS[3], k.count("+"), len(k), k)):
        path = W / (key + ".layout")
        if path.exists():
            continue
        e.guard()
        g = sh.union_all([geo[k] for k in key.split("+")])
        p = n.audit.route.project(n.row(key, g))[1]
        l, s, r, u = p.buffer(12).bounds
        x, y, X, Y = floor(l / 3) * 3, floor(s / 3) * 3, ceil(r / 3) * 3, ceil(u / 3) * 3
        t = rio.transform.from_origin(x, Y, 3, 3)
        z = mosaic[(d - Y) // 3 : (d - y) // 3, (x - a) // 3 : (X - a) // 3].astype(float)
        needed = n.audit.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        missing = int((needed & ~np.isfinite(z)).sum())
        print(key, missing, int(needed.sum()), flush=True)
        job = dict(n.row(key, g), floor_m=data["floor_m"], road_m=p.distance(roads))
        result = f.evaluate(job, (z, t))
        if missing:
            result.update(
                host="gis.dogami.oregon.gov", missing=missing, required_cells=int(needed.sum())
            )
        result.update(road_m=job["road_m"], floor_m=data["floor_m"])
        print(result.get("assessment"), result.get("return_m"), flush=True)
        save(path, result)


def identify():
    init()
    for i, k in enumerate(o.LOTS):
        p = sh.geometry.shape(e.load("private")[k]["geometry"]).representative_point()
        from pyproj import Transformer

        x, y = Transformer.from_crs(4326, 6557, always_xy=True).transform(p.x, p.y)
        e.get(
            "nativeSample" + str(i),
            o.DTM.replace("/Lidar/", "/lidar/") + "/identify",
            dict(
                geometry=f"{x},{y}",
                geometryType="esriGeometryPoint",
                sr=6557,
                pixelSize="3,3",
                f="json",
                returnCatalogItems="true",
                returnGeometry="false",
            ),
        )
        d = e.load("nativeSample" + str(i))
        print(
            k,
            d.keys(),
            d.get("value"),
            d.get("catalogItemVisibilities"),
            [x["attributes"].get("Name") for x in (d.get("catalogItems") or {}).get("features", [])],
        )


def north_subsets(row):
    prior = pinned("data/snowrecon_us_wa_north_follow.json")
    geos = dict(zip(row["lots"], map(sh.geometry.shape, row["parcel_shapes"])))
    info = e.load(WA[1] + ".info")
    a, b, c, d = info["bounds"]
    t = rio.transform.from_origin(a, d, 3, 3)
    z = np.load(W / (WA[1] + ".npy"))
    rows = []
    for v in prior["subsets_10m"]:
        if v.get("tier") != "steep_review":
            continue
        poly = sh.union_all([geos[p] for p in v["lots"]])
        g = n.audit.route.project(n.row(WA[1], poly))[1]
        required = n.audit.geometry_mask([g.buffer(5)], z.shape, t, invert=True)
        missing = int((required & ~np.isfinite(z)).sum())
        assert missing > 0
        rows.append(
            dict(
                lots=v["lots"],
                missing=missing,
                required_cells=int(required.sum()),
                status="pending",
                reason="Same incomplete King 2021 tile as parent",
            )
        )
    return rows


def washington(proofs):
    import snowrecon_or_blocks_lidar as old

    gaps = {}
    for i, r in enumerate([*cards(), pierce()]):
        uid = WA[i]
        row = e.load(uid + ".result")
        urls = [x["downloadURL"] for x in e.load("cat" + str(i))["items"]]
        files = [x for x in proofs if x["url"] in urls]
        assert len(files) == len(urls)
        row.update(
            bytes=sum(t["bytes"] for t in files),
            products=urls,
            lots=r["lots"],
            floor_m=r["floor_m"],
            road_m=r["road_m"],
            strips=r.get("strips", []),
        )
        if i == 1:
            row["prior_subsets"] = north_subsets(r)
        if i == 0:
            row["second_source"] = e.load("western.result")
            assert row["second_source"]["missing"] == row["required_cells"]
        row["reason"] = (
            f"{row['missing']}/{row['required_cells']} required 3 m cells missing on the footprint plus 5 m after all indexed tiles"
        )
        if i < 2:
            side = ["south", "north"][i]
            blocks = pinned("docs/snowrecon_us/fs-edge/wa-" + side + ".ledger.json.gz")
            block = next(b for d in blocks for b in d["blocks"] if b["block_id"] == r["block_id"])
            lots = block["lots"]
            adj = {k: lots[k].get("neighbors", lots[k]["same"]) for k in r["lots"]}
            row["unidentified"] = {k: lots[k].get("unidentified_neighbors") for k in r["lots"]}
            row["basis"] = (
                "ring ledger" if i == 0 else "block adjacency only; full external ring unknown"
            )
        else:
            cluster = old.layouts("WA")[uid]["cluster"]
            lots = next(c["lots"] for c in old.ledger("WA")["clusters"] if c["key"] == cluster)
            adj = {k: lots[k]["neighbours"] for k in r["lots"]}
            row["basis"] = (
                "original western block ledger; one-lot representative, not the six-lot claim key"
            )
        row["adjacent"] = adj
        row["outside_block"] = sorted(set().union(*adj.values()) - set(lots))
        row["outside_layout"] = sorted(set().union(*adj.values()) - set(r["lots"]))
        gaps[uid] = row
    return gaps


def table():
    rows = {}
    for i, r in enumerate(candidates()):
        if r["county"] == "Deschutes":
            reason = "Incomplete Pole Creek coverage per #442; target block cannot independently calibrate itself"
        elif r["snowrecon_id"] == e.load("control.result")["id"]:
            reason = "Smallest single-lot Lake footprint. Southeast D22 empty. Sycan 2021 native control on the same area."
        elif single_tile(r):
            reason = "Larger footprint. Independent Lake control already selected."
        else:
            reason = "No single catalog envelope contains the buffered footprint"
        rows[r["snowrecon_id"]] = dict(
            reason=reason,
            area_m2=r["m2"],
            enclosing_tiles=single_tile(r),
            projects=(
                [x["attributes"]["Name"] for x in e.load(f"q{i}")["features"]]
                if r["county"] == "Lake"
                else []
            ),
        )
    rows[o.OB] = dict(reason="Same parcel as Deschutes #3")
    return rows


def samples():
    ans = {}
    for i, k in enumerate(o.LOTS):
        d = e.load("nativeSample" + str(i))
        ans[k] = [
            r["attributes"]["Name"]
            for r, v in zip(d["catalogItems"]["features"], d["properties"]["Values"])
            if v != "NoData"
        ]
    return ans


PNW = "PNW-53053-0718201000"


def format_or(key, r):
    if r["status"] != "measured":
        return [f"DOGAMI · pending. {r['missing']} of {r['required_cells']} required cells missing."]
    label = {"pass": "terrain gates clear", "fail": "terrain gates missed"}.get(
        r["assessment"], r["assessment"]
    )
    lines = [
        f"DOGAMI 3 ft lidar · {label}. Diagnostic only. Published tier unchanged.",
        f"{r['vertical_m']} m above floor · {r['return_m']} m return · road gap {r['road_m']} m · {r['days']} days.",
    ]
    for gate, v in r["gates"].items():
        if not v["pass"]:
            if gate == "steep":
                continue
            unit = "days" if gate == "capacity" else "m"
            lines.append(
                f"{gate.capitalize()} short by {-v['margin']} {unit}."
                if gate != "transport"
                else "No qualifying transport route."
            )
    for name, field in [("Cat", "cat"), ("Descent", "descent")]:
        v = r[field]
        lines.append(
            f"{name} · {v['length_m']} m, {v['steep_hits']} cells over 35°, {v['sustained_hits']} sustained."
            if v
            else f"{name} unavailable."
        )
    exposure = {True: "yes", False: "none detected", None: "unknown"}[r["upslope_steep_within_100m"]]
    lines.append(
        f"Over 35° on {r['steep_pct']}% of terrain. Longest run {r['steep_max_run_m']} m. Steep terrain above the return within 100 m: {exposure}. Exposure only, no avalanche forecast."
    )
    if o.LOTS[3] == key:
        lines.append(
            "Deschutes 2011 bare earth at the sample point. The state mosaic mixes survey years."
        )
    else:
        lines.append(
            "Deschutes 2023 bare earth at the central lot sample. The state mosaic mixes survey years."
        )
    return lines


def update_cards(rows, gaps):
    path = PUBLIC / "lidar-ept.json"
    data = read(path)
    for uid, key in read(o.OUT / "results.json")["oregon"]["cards"].items():
        data[uid] = format_or(key, rows[key])
        for lot in key.split("+"):
            overlap = read(o.OUT / "results.json")["oregon"]["overlaps"][lot]
            if overlap:
                data[uid].append(
                    f"Excluded public boundary strip on {lot} · {overlap['max_depth_m']} m deep, {overlap['area_m2']} m²."
                )
        if key == o.LOTS[3]:
            pair = rows["+".join([o.LOTS[2], key])]
            data[uid].append(
                f"With adjoining 1710000000101 · {pair['assessment']} on terrain only, {pair['days']} days. Common ownership unknown."
            )
        if o.LOTS[2] in key or key == o.LOTS[3]:
            data[uid].append(
                "No lead decision. Owner type, title restrictions, easements, winter access and sale status unverified here. Resort or club screening separate."
            )
    for uid, r in gaps.items():
        data[PNW if uid == WA[2] else uid] = [
            f"Washington · 1 m lidar pending. {r['reason']}.",
            f"USGS · {r['bytes']} native bytes. No gap filling or new terrain verdict.",
        ]
    save(path, data)


def publish():
    init()
    OUT.mkdir(exist_ok=True)
    prior = read(o.OUT / "results.json")["oregon"]
    rows = {k: e.load(k + ".layout") for k in prior["layouts"]}
    tiles = [read(p) for p in sorted(W.glob("*.proof"))]
    gaps = washington(tiles)
    receipts = {p.stem: e.proof(p.stem) for p in sorted(W.glob("*.meta"))}
    charges, free = zip(*(map(int, r.split()) for r in (W / "charges").read_text().splitlines()))
    attempts = [json.loads(r) for r in (W / "attempts").read_text().splitlines()]
    assert sum(charges) == int((W / "meter").read_text()) <= 2**31
    save(
        OUT / "sources.json",
        dict(
            pin=PIN,
            bytes=sum(charges),
            free_bytes=dict(start=free[0], minimum_during_requests=min(free), after=e.guard()),
            attempts=attempts,
            tiles=tiles,
            requests=receipts,
            control_grids=[e.load("first.info"), e.load("control.info")],
            controls=controls(),
            candidates=table(),
            sample_projects=samples(),
        ),
    )
    save(
        OUT / "results.json",
        dict(
            layouts=rows,
            adjacent=prior["adjacent"],
            best_clear=o.best(rows),
            excluded=prior["excluded"],
            overlaps=prior["overlaps"],
            ledger=ledger(),
            washington=gaps,
        ),
    )
    update_cards(rows, gaps)


def run():
    catalog()
    for i, r in enumerate(cards()):
        wa_grid(i)
        measure(r, WA[i])
    lewis()
    g = sh.geometry.shape(pierce()["geometry"])
    e.get(
        "cat2",
        e.TNM,
        dict(
            bbox=",".join(map(str, g.buffer(0.003).bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=100,
        ),
    )
    wa_grid(2)
    measure(pierce(), WA[2])
    dog_query()
    control_grid()
    assert not any(e.load("control.info")["filled_cells"].values())
    sycan()
    land()
    identify()
    orgrid()
    score()
    publish()


if __name__ == "__main__":
    run()
