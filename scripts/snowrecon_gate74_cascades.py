"""OR/WA SEARCH-GATE-2 adapter. Use the pinned shared gate and unmodified regional engine."""

import csv, os, math, subprocess
from pathlib import Path
from collections import Counter
import numpy as np
import snowrecon_search_gate2 as gate
import snowrecon_cal74 as cal
import snowrecon_cascades as c
from snowrecon_cascades import ROOT, read, save, sh, transform, nw

D = ROOT / "data"
OUT = D / "snowrecon_us_gate74_cascades"
DOC = ROOT / "docs/snowrecon_us/gate74-cascades"
W = Path(os.getenv("EOR74_WORK", "/tmp/sr74a"))
PIN = "4b4a85e5bd7bef01148417313d1a97dce9e0ba1e"
ENGINE = "0661c359d2eba1c433f9b08accd72b1be623e0b6"


def controls():
    cal.init()
    ref = read(cal.DOC / "calibration.json")
    cal.replay()
    area, halo = gate.search_hint(read(cal.prev.OUT / "MT.json"), cal.edge.xy)
    assert area.covers(transform(cal.edge.xy, sh.geometry.shape(read(cal.sg.OUT)["card"]["geometry"])))
    save(cal.W / "hint", dict(area_km2=area.area / 1e6, halo_km2=halo.area / 1e6))
    save(cal.W / "ratios", ref["corridor"]["ratios"])
    cal.surface()
    archive = W / "controls"
    archive.mkdir(exist_ok=True)
    # Use the pinned matched-site ratios. No new transfers for the nine historical comparisons.
    scratch = cal.W / "coarse"
    scratch.mkdir(exist_ok=True)
    if not (scratch / "bytes").exists():
        (scratch / "bytes").write_text("0")
    if not (scratch / "disk").exists():
        (scratch / "disk").write_text(str(cal.rb.disk()))
    from unittest.mock import patch

    with patch.object(cal, "DOC", archive):
        cal.report()
    d = read(archive / "calibration.json")
    for k in ["search", "corridor", "options", "ranking", "lidar"]:
        assert d[k] == ref[k], k
    save(OUT / "controls.json", dict(module=PIN, engine=ENGINE, **d))


def previous():
    control = read(OUT / "controls.json")
    assert control["ranking"][-1]["land"] == gate.EXCLUDED
    pair = read(D / "snowrecon_us_or3_pair/results.json")
    lots = pair["lots"]
    graph = {k: set(v["adjacent"]) & set(lots) for k, v in lots.items()}
    groups = gate.same_owner(
        graph,
        {k: pair["block_id"] if v["same_owner"] else None for k, v in lots.items()},
        [k for k, v in lots.items() if v["same_owner"]],
    )
    matches = {"+".join(g): pair["layouts"].get("+".join(g), {}).get("terrain", {}) for g in groups}
    print("Deschutes", len(matches), Counter(m.get("status") for m in matches.values()))
    assert matches["1710000000101+1710000000103"]["return_m"] == 261.4051513671875
    assert set(matches) == set(pair["layouts"])
    exclusions = {}
    records = {}
    for path in sorted(D.glob("snowrecon_us_*/sites.json")):
        items = read(path)
        if not isinstance(items, dict):
            continue
        for key, row in items.items():
            if not key.startswith(("EOR-", "WEC-", "SC-", "PNW-", "OBW-OR", "OBW-WA")) or not isinstance(
                row, dict
            ):
                continue

            def add(label, f):
                if isinstance(f, dict) and "n" in f and "r2" in f:
                    records[path.parent.name + "/" + key + "/" + label] = dict(
                        rank=row.get("rank"), fit=f, status=gate.floor_status(f)
                    )

            if row.get("rank") in (384, 459):
                verdict = gate.land_status(
                    inside=any(lot["inside"] for lot in row["lot_footprints"].values())
                )
                assert verdict == gate.EXCLUDED == row["rule10"]
                exclusions[key] = dict(rank=row["rank"], land=verdict, lots=row["lot_footprints"])
            add("site", row.get("fit"))
            for k, v in (row.get("layouts") or {}).items():
                add(k, v.get("fit"))
    near = {k: v for k, v in records.items() if v["status"] == "floor_near_miss"}
    assert {273, 296} <= {v["rank"] for v in near.values()}
    save(OUT / "historical-near.json", near)
    print("fits", len(records), len(near))
    save(
        OUT / "previous.json",
        dict(
            exclusions=exclusions,
            deschutes={
                k: dict(
                    reason=pair["layouts"][k]["reason"],
                    **{
                        j: m[j]
                        for j in ["status", "assessment", "return_m", "vertical_m", "floor_m", "days"]
                        if j in m
                    },
                )
                for k, m in matches.items()
            },
            records=records,
        ),
    )


def replay():
    from affine import Affine

    source = read(D / "snowrecon_us_return_cascades/measured556.json")
    base = read(c.OUT / "lidar.json")["layouts"]
    results = {}
    for prefix in ["53073-39", "53037-21-12"]:
        w = c.W / "native" / (prefix + "-measure")
        for item in read(w / "dem")["items"]:
            proof = read((w.parent / Path(item["downloadURL"]).name).with_suffix(".proof"))
            assert proof["native"] == proof["verified"]
        z = np.load(w / "block.npy", mmap_mode="r")
        bounds = read(w / "block.info")["bounds"]
        t = Affine(1, 0, bounds[0], 0, -1, bounds[3])
        geo = {k: sh.geometry.shape(v) for k, v in source.items() if k.startswith(prefix)}
        p = sh.union_all(list(geo.values()))
        roads = nw.n.roads(p, p.centroid.x)
        for k, g in geo.items():
            f = gate.site_fit(g)
            r = nw.measure(w, k, g, z, t, roads)
            print(k, r.get("return_m"), base[k].get("return_m"), f, flush=True)
            assert not r["missing"] and r.get("return_m") == base[k].get("return_m")
            assert f["floor_m"] == r["fit"]["floor_m"]
            results[k] = dict(
                fit=f,
                **{
                    j: r[j]
                    for j in ("return_m", "assessment", "status", "road_m", "vertical_m", "missing")
                    if j in r
                },
            )
    assert len(results) == 15
    save(OUT / "replay.json", results)


def counties():
    import fiona

    with fiona.open("zip://" + str(c.CACHE / "us/tl_2025_us_county.zip")) as src:
        ids = set(c.codes()) | set(c.mask.COUNTIES)
        return {
            r["properties"]["GEOID"]: transform(cal.edge.xy, sh.geometry.shape(r["geometry"]))
            for r in src
            if r["properties"]["GEOID"] in ids
        }


def schedule():
    assert len(read(OUT / "replay.json")) == 15
    assert len(read(OUT / "previous.json")["deschutes"]) == 401
    for folder in ("windows", "grids", "dem"):
        (W / folder).mkdir(exist_ok=True)
    areas = counties()
    nodes = []
    regions = []
    summary = {}
    for region, root, codes in [("eor", c.mask.OUT, c.mask.COUNTIES), ("cascades", c.OUT, c.codes())]:
        info = read(root / "stations.json")
        stations = {k: dict(lat=r["latlon"][0], lon=r["latlon"][1]) for k, r in info["stations"].items()}
        grid = dict(nodes=[], spacing_m=2000, fits={}, stations=stations)
        project = c.Transformer.from_crs(4326, info["crs"], always_xy=True).transform
        xy = c.Transformer.from_crs(info["crs"], 5070, always_xy=True).transform
        for row in csv.DictReader((root / "nodes.csv").open()):
            x, y = int(row["easting"]), int(row["northing"])
            k = f"{x}_{y}"
            f = dict(
                n=int(row["n"]),
                r2=float(row["r2"]) if row["r2"] else None,
                floor_m=float(row["floor_m"]) if row["floor_m"] else None,
                stations=row["stations"].split("|"),
            )
            grid["nodes"].append((x / 2000, y / 2000, k))
            grid["fits"][k] = f
            if gate.floor_status(f) == "qualified":
                nodes.append((*xy(x, y), region, k))
        area, halo = gate.search_hint(grid, project)
        scope = sh.union_all([areas[k] for k in codes])
        regions.extend([scope, transform(xy, halo)])
        save(W / "grids" / (region + ".json"), grid)
        save(W / (region + ".region"), dict(region=scope.wkb_hex))
        summary[region] = dict(
            hint_km2=area.area / 1e6,
            halo_km2=halo.area / 1e6,
            counties=sorted(codes),
            qualified=sum(p[2] == region for p in nodes),
        )
    save(W / "nodes", nodes)
    save(OUT / "hint.json", summary)
    region = sh.union_all(regions)
    sh.prepare(region)
    jobs = {}
    for x in range(math.floor(region.bounds[0] / 12000), math.ceil(region.bounds[2] / 12000)):
        for y in range(math.floor(region.bounds[1] / 12000), math.ceil(region.bounds[3] / 12000)):
            box = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
            if region.intersects(box):
                jobs[f"{x}_{y}"] = sorted(
                    cal.edge.terrain_files(transform(cal.edge.ll, box.buffer(3000).envelope))
                )
    save(W / "schedule", jobs)
    print(summary, len(jobs))


def engine():
    import snowrecon_regate74 as b

    b.W = W
    b.a.OUT = W / "grids"
    b.a.STATES = ["eor", "cascades"]
    return b


def setup():
    engine().setup()


def scan(job):
    import snowrecon_regate74 as regional

    regional.scan(job)


def run():
    from multiprocessing import get_context

    b = engine()
    jobs = read(W / "schedule")
    tasks = [
        (k, v)
        for k, v in jobs.items()
        if any(b.source(t).exists() for t in v) and not (W / "windows" / k).exists()
    ]
    print(len(tasks), flush=True)
    with get_context("spawn").Pool(4, initializer=setup) as pool:
        list(pool.imap_unordered(scan, tasks))


def tiles():
    import requests, rasterio
    from concurrent.futures import ThreadPoolExecutor

    cal.rb.W = W
    log = W / "transfers"
    sizes = read(log) if log.exists() else {}
    for key in ["n45w118", "n46w118", "n45w119", "n46w119", "n44w119"]:
        if key in sizes:
            continue
        cal.rb.disk()
        dst = W / "dem" / ("USGS_13_" + key + ".tif")
        url = cal.edge.mt.AWS + key + "/" + dst.name
        with requests.head(url, timeout=35) as h:
            h.raise_for_status()
            size = int(h.headers["Content-Length"])
        print(key, size, flush=True)
        if size + sum(sizes.values()) + read(OUT / "controls.json")["meter"] > 2**31 - 120 * 2**20:
            continue
        sizes[key] = size
        save(log, sizes)
        tmp = dst.with_suffix(".part")
        tmp.touch()
        chunk = 12 * 2**20

        def get(i):
            cal.rb.disk()
            j = min(i + chunk, size) - 1
            with requests.get(url, headers={"Range": f"bytes={i}-{j}"}, stream=True, timeout=90) as r:
                assert r.status_code == 206 and r.headers["Content-Range"] == f"bytes {i}-{j}/{size}"
                data = r.content
                assert len(data) == j - i + 1
                with tmp.open("r+b") as f:
                    f.seek(i)
                    f.write(data)

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(get, range(0, size, chunk)))
        with rasterio.open(tmp) as src:
            assert src.width > 0 and src.crs
        tmp.replace(dst)


def prepare():
    """Compile the unchanged companion scanner from #567."""
    W.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk")
    flags = ["-isysroot", str(sdk)] if sdk.is_dir() else []
    subprocess.run(
        [
            "c++",
            *flags,
            "-O3",
            "-std=c++17",
            "-shared",
            "-fPIC",
            str(ROOT / "scripts/snowrecon_gate74.cpp"),
            "-o",
            "scan.so",
        ],
        cwd=W,
        check=True,
    )


def rank():
    import snowrecon_return_cascades as r

    ids, tree = r.ledger()
    b = engine()
    b.OUT = OUT
    b.DOC = DOC
    save(W / "measured", {k: sh.geometry.mapping(g) for k, g in zip(ids, tree.geometries)})
    b.features()
    rows = read(DOC / "corridors.geojson")["features"]
    areas = counties()
    for i, a in enumerate(rows, 1):
        p = a["properties"]
        line = transform(cal.edge.xy, sh.geometry.shape(a["geometry"]))
        (code,) = [k for k, g in areas.items() if g.covers(sh.Point(line.coords[-1]))]
        p.update(ordinal=i, county=code, region=p["state"], return_m=p["drop_m"])
    save(W / "top", rows)
    jobs = read(W / "schedule")
    coverage = read(OUT / "coverage.json")
    windows = set(coverage["windows"])
    save(
        OUT / "gaps.json",
        {
            k: dict(missing=sorted(set(v) - set(coverage["tiles"])), read_core=k in windows)
            for k, v in jobs.items()
            if k not in windows or set(v) - set(coverage["tiles"])
        },
    )


def parcels():
    import snowrecon_return_cascades as r
    from unittest.mock import patch

    r.W = W
    for st in ("OR", "WA"):
        if (c.W / st).exists() and not (W / st).exists():
            (W / st).symlink_to(c.W / st)
    r.land()
    from snowrecon_or_gaps import DOUGLAS_URL
    from snowrecon_pnw_sweep import SOURCES

    with patch.dict(SOURCES, Douglas=(DOUGLAS_URL, "TAXID")):
        r.crosscheck()


def ski():
    import snowrecon_return_cascades as r

    r.W = W
    r.ski()


def baker():
    """Check the Baker base and all touching parcels from the county geometry."""
    from snowrecon_pnw_sweep import SOURCES
    from snowrecon_rank61 import h
    from snowrecon_inholdings70 import n, m

    anchor = "08S38E02900"
    w = W / "land"
    w.mkdir(exist_ok=True)
    nw.W = w
    path = W / "baker-ring"
    if not path.exists():
        feature = next(a for a in read(W / "top") if a["properties"]["id"] == "-145_219.1869775")
        point = sh.Point(feature["geometry"]["coordinates"][-1])
        url, field = SOURCES["Baker"]

        def query(bounds):
            return {r[field]: g for r, g in nw.query(w, url, field, bounds=bounds)}

        seed = query(point.buffer(0.00002).bounds)[anchor]
        assert seed.covers(point)
        save(
            path,
            {
                j: sh.geometry.mapping(g)
                for j, g in query(seed.buffer(0.0001).bounds).items()
                if g.intersects(seed)
            },
        )
    geo = read(path)
    assert len(geo) == 3
    lots = {k: sh.geometry.shape(g) for k, g in geo.items()}
    footprint = sh.union_all(list(lots.values())).envelope.buffer(0.0002)
    url = h.SMA + "/query"
    result = W / "baker-sma"
    if not result.exists():
        d = nw.fetch(
            w,
            url,
            dict(
                f="json",
                where="1=1",
                geometry=",".join(map(str, footprint.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                returnGeometry="false",
                outFields="OBJECTID,ADMIN_AGENCY_CODE",
            ),
        )
        assert not d.get("exceededTransferLimit")
        save(result, [r["attributes"] for r in d["features"]])
    parts = []
    for item in read(result):
        if item["ADMIN_AGENCY_CODE"] in ("PVT", "UNK", None):
            continue
        oid = str(item["OBJECTID"])
        cache = w / ("sma" + oid)
        if not cache.exists():
            remaining = (
                2**31
                - read(OUT / "controls.json")["meter"]
                - sum(read(W / "transfers").values())
                - nw.logs(w)["bytes"]
            )
            assert remaining > 60 * 2**20
            d = nw.fetch(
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
                min(120000000, remaining - 60 * 2**20),
            )
            assert len(d["features"]) == 1
            cache.write_bytes(sh.geometry.shape(d["features"][0]["geometry"]).wkb)
        parts.append(sh.make_valid(sh.clip_by_rect(sh.from_wkb(cache.read_bytes()), *footprint.bounds)))
    print("SMA", read(result), flush=True)
    sma = sh.union_all(parts)
    fee, _ = c.fees("OR")
    items = [[k, None, None, v] for k, v in geo.items()]
    travel = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    rows = {}
    for k, g in lots.items():
        p = transform(c.mask.project, g)
        public = transform(c.inverse, c.local(fee, transform(c.project, g)))
        layers = {}
        for name, layer in [("pad", public), ("sma", sma)]:
            cut = p.intersection(transform(c.mask.project, sh.clip_by_rect(layer, *footprint.bounds)))
            v = c.fs.ob.overlap(p, cut)
            layers[name] = dict(
                area_m2=cut.area,
                depth_m=v["max_depth_m"] if v else 0,
                width_m=m.width(cut) if cut.area else 0,
            )
        print(k, layers, flush=True)
        assert any(max(x["depth_m"], x["width_m"]) > 5 for x in layers.values())
        rows[k] = dict(
            sources=layers,
            fit=gate.site_fit(g),
            shared_m=(
                p.boundary.intersection(transform(c.mask.project, lots[anchor]).boundary).length
                if k != anchor
                else None
            ),
            getting_there_km=n.travel(travel, k),
            reason="boundary review",
            prior="fs-edge/or via #550",
            county="taxlot geometry only",
        )
    save(OUT / "baker.json", dict(anchor=anchor, corridor="-145_219.1869775", lots=rows))


def chelan():
    from snowrecon_pnw_sweep import SOURCES
    from snowrecon_inholdings70 import m

    w = W / "land"
    nw.W = w
    url = SOURCES["WA"][0]
    fee, _ = c.fees("WA")

    def parcels(key, bounds):
        target = w / ("geo-" + key)
        if not target.exists():
            rows = list(nw.query(w, url, "ORIG_PARCEL_ID,VALUE_BLDG,VALUE_LAND", bounds=bounds))
            save(target, [[a, sh.geometry.mapping(g)] for a, g in rows])
        return [(str(a["ORIG_PARCEL_ID"]).strip(), a, sh.geometry.shape(g)) for a, g in read(target)]

    rows = {}
    for feature in read(W / "pad"):
        r = feature["properties"]
        if r["county"] != "53007" or r["public_only"]:
            continue
        line = sh.geometry.shape(feature["geometry"])
        base = sh.Point(line.coords[-1])
        key = str(r["ordinal"])
        lots = parcels(key, base.buffer(0.00003).bounds)
        print(key, [(k, g.covers(base)) for k, a, g in lots], flush=True)
        for lot, a, g in lots:
            if not g.covers(base):
                continue
            assert lot.isdigit()
            p = transform(c.project, g)
            ring = parcels(lot, transform(c.inverse, p.buffer(6)).bounds)
            # Also audit any lot carrying at least half the line, even if it does not touch the base.
            majority = {v["lot"] for v in read(w / key)[key]["intersections"] if v["share"] >= 0.5}
            known = {k for k, a, g in ring}
            if majority - known:
                ring.extend(
                    row
                    for row in parcels("upper-" + key, line.envelope.buffer(0.0001).bounds)
                    if row[0] in majority - known
                )
            save(w / ("scope-" + lot), {k: sh.geometry.mapping(geom) for k, attr, geom in ring})
            parts = {}
            for k, attr, geom in ring:
                q = transform(c.project, geom)
                gap = q.distance(p)
                if gap > 5 and k not in majority:
                    continue
                assert k.isdigit()
                cut = q.intersection(c.local(fee, q))
                depth = c.depth(q, cut)
                depth["width_m"] = m.width(cut) if cut.area else 0
                parts[k] = dict(
                    gap_m=gap,
                    carries_half=k in majority,
                    shared_m=p.boundary.intersection(q.boundary).length if k != lot else None,
                    pad=depth,
                    improvement=attr["VALUE_BLDG"],
                    land_value=attr["VALUE_LAND"],
                )
                print(k, gap, depth, flush=True)
            assert lot in parts and majority <= parts.keys()
            rows[lot] = dict(
                corridor=r["id"], lots=parts, fit=gate.site_fit(g), geometry=sh.geometry.mapping(g)
            )
            save(W / "chelan", rows)


def surface(bounds, key):
    from snowrecon_rank61 import h

    w = W / "land"
    nw.W = w
    file = w / ("agency-" + key)
    if not file.exists():
        d = nw.fetch(
            w,
            h.SMA + "/query",
            dict(
                f="json",
                where="1=1",
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                returnGeometry="false",
                outFields="OBJECTID,ADMIN_AGENCY_CODE",
            ),
        )
        assert not d.get("exceededTransferLimit")
        save(file, [x["attributes"] for x in d["features"]])
    parts = []
    for item in read(file):
        agency = item["ADMIN_AGENCY_CODE"]
        if agency in (None, "UNK", "UND", "PVT"):
            continue
        oid = str(item["OBJECTID"])
        cache = w / ("sma" + oid)
        if not cache.exists():
            if (c.W / "blm" / oid).exists():
                cache = c.W / "blm" / oid
            else:
                raise ValueError("missing public geometry", oid)
        parts.append((agency, sh.make_valid(sh.clip_by_rect(sh.from_wkb(cache.read_bytes()), *bounds))))
    return parts


def wa_evidence():
    from snowrecon_inholdings70 import n, m

    rows = read(W / "chelan")
    items = []
    for lot, v in rows.items():
        shapes = {
            key: sh.geometry.shape(g)
            for key, g in read(W / "land" / ("scope-" + lot)).items()
            if key in v["lots"]
        }
        assert set(shapes) == set(v["lots"])
        parts = surface(
            sh.union_all(list(shapes.values())).envelope.buffer(0.001).bounds,
            lot + "-upper" if any(r["gap_m"] > 5 for r in v["lots"].values()) else lot,
        )
        print(lot, [k for k, g in parts], flush=True)
        sma = transform(c.project, sh.union_all([g for k, g in parts]))
        for k, g in shapes.items():
            q = transform(c.project, g)
            cut = q.intersection(sma)
            item = v["lots"][k]
            item["sma"] = dict(**c.depth(q, sma), width_m=m.width(cut) if cut.area else 0)
            item["fit"] = gate.site_fit(g)
            item["reason"] = (
                "boundary review"
                if any(max(item[name]["width_m"], item[name]["depth_m"]) > 5 for name in ("pad", "sma"))
                else item["fit"]["status"]
            )
            item["built_flag"] = item["improvement"] > 0 if item["improvement"] is not None else None
            items.append([k, None, None, sh.geometry.mapping(g)])
        v.pop("geometry")
        v["grouping"] = (
            "pending_retry (atlas.co.chelan.wa.us timed out in #530). Common ownership unknown."
        )
        print([(k, r["sma"], r["reason"]) for k, r in v["lots"].items()], flush=True)
    travel = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    for v in rows.values():
        for k, r in v["lots"].items():
            r["getting_there_km"] = n.travel(travel, k)
    save(OUT / "chelan.json", rows)


def tribal_coverage(rows):
    import fiona

    result = {}
    with fiona.open("zip://" + str(c.CACHE / "us/tl_2025_us_aiannh.zip")) as src:
        for a in rows:
            line = sh.geometry.shape(a["geometry"])
            result[a["properties"]["id"]] = [
                f["properties"]["GEOID"]
                for f in src.filter(bbox=line.bounds)
                if sh.geometry.shape(f.geometry).covers(line)
            ]
    return result


def publish():
    checks = {
        k: v for file in (W / "land").iterdir() if file.name.isdigit() for k, v in read(file).items()
    }
    distances = read(W / "ski.json")
    rows = []
    pad = read(W / "pad")
    tribal = tribal_coverage(pad)
    review = read(OUT / "baker.json")
    wa = read(OUT / "chelan.json")
    near = read(OUT / "historical-near.json")
    for anchor, item in wa.items():
        for k, lot in item["lots"].items():
            if lot["fit"]["status"] == "floor_near_miss":
                near["chelan/" + k + "/site"] = dict(rank=None, fit=lot["fit"], status="floor_near_miss")
    save(OUT / "near.json", near)
    for a in pad:
        p = a["properties"]
        i = str(p["ordinal"])
        v = checks[i]
        d = distances[i]
        status = gate.land_status(inside=d == 0, near=d <= 20000)
        p["tribal_coverage"] = tribal[p["id"]]
        if v.get("sma_retry") == "HTTP 500":
            line = sh.geometry.shape(a["geometry"])
            agency = surface(line.envelope.buffer(0.0001).bounds, "line-" + i)
            v["initial_sma_error"] = v.pop("sma_retry")
            v["sma"] = sorted({name for name, g in agency if g.intersects(line)})
            public = sh.union_all([g for name, g in agency])
            v["sma_public"] = public.covers(line)
            v["sma_uncovered_m"] = transform(c.project, line.difference(public)).length
        anchor = next((k for k, x in wa.items() if x["corridor"] == p["id"]), None)
        if anchor:
            assert any(lot["lot"] == anchor and lot["base"] for lot in v["intersections"])
            item = wa[anchor]["lots"][anchor]
            land = item["reason"]
            p["base_lot"] = anchor
            p["base_fit"] = item["fit"]
            p["getting_there_km"] = item["getting_there_km"]
            p["improvement"] = item["improvement"]
            if land == "boundary review":
                p["boundary"] = dict(sources={k: item[k] for k in ("pad", "sma")})
        elif p["id"] == review["corridor"]:
            p["base_lot"] = review["anchor"]
            p["getting_there_km"] = review["lots"][review["anchor"]]["getting_there_km"]
            assert any(lot["lot"] == review["anchor"] and lot["base"] for lot in v["intersections"])
            land = "boundary review"
            p["boundary"] = review["lots"][review["anchor"]]
        elif p["tribal_coverage"]:
            land = "tribal land review"
        elif p["public_only"] and v.get("sma_public"):
            land = "public corridor"
        elif (
            p["public_only"]
            and "intersections" in v
            and not any(lot["eligible_geometry"] for lot in v["intersections"])
        ):
            land = "map disagreement"
        elif v.get("sma_retry") or v.get("parcel_retry"):
            land = "pending_retry"
        else:
            raise ValueError("Review land before publication", i)
        rows.append(
            dict(
                p,
                **v,
                land=land,
                rule10=status,
                operating_distance_m=d,
                path=a["geometry"]["coordinates"],
            )
        )
    rows.sort(key=lambda r: gate.sort_key(dict(land=r["rule10"], rank_m=r["rank_m"])))
    save(
        DOC / "cards.json",
        dict(rows=rows, near=read(OUT / "near.json"), regions=read(OUT / "coverage.json")["states"]),
    )
    sources = nw.logs(W / "land")
    save(OUT / "land-sources.json", sources)
    control = read(OUT / "controls.json")
    transfers = read(W / "transfers")
    total = control["meter"] + sum(transfers.values()) + sources["bytes"]
    disk = (
        [int(x) for x in (W / "disk").read_text().split()]
        + control["free_bytes"]
        + [r[k] for r in sources["requests"] for k in ("before", "after")]
    )
    assert total <= 2**31 and min(disk) >= 5 * 2**30
    coverage = read(OUT / "coverage.json")
    save(
        OUT / "handoff.json",
        dict(
            regional_verdict="SEARCH-GATE-2 partial coverage",
            regions=coverage["states"],
            land=Counter(r["land"] for r in rows),
            rule10=Counter(r["rule10"] for r in rows),
            replayed=len(read(OUT / "replay.json")),
            new_leads=[],
            near=len(read(OUT / "near.json")),
            wa_dnr="HTTP 403 recorded in #542, no bypass",
            transfers=transfers,
            bytes=total,
            minimum_free_bytes=min(disk),
            disk_checks=len(disk),
        ),
    )
    print(read(OUT / "handoff.json"))


def land_step(action):
    """All geometry services share the remaining allowance, including fallback queries."""
    from unittest.mock import patch

    base = read(OUT / "controls.json")["meter"] + sum(read(W / "transfers").values())
    original = nw.fetch

    def bounded(folder, url, params, limit=8000000):
        used = nw.logs(folder)["bytes"] if (folder / "log").exists() else 0
        remaining = 2**31 - base - used - 131072
        if remaining <= 0:
            raise RuntimeError("budget")
        return original(folder, url, params, min(remaining, limit))

    with patch.object(nw, "fetch", bounded):
        action()


if __name__ == "__main__":
    import argparse

    actions = {
        f.__name__: f
        for f in (
            prepare,
            controls,
            previous,
            replay,
            schedule,
            tiles,
            run,
            rank,
            baker,
            parcels,
            chelan,
            wa_evidence,
            ski,
            publish,
        )
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", nargs="+", choices=actions)
    for action in parser.parse_args().steps:
        step = actions[action]
        if step in (baker, parcels, chelan, wa_evidence, publish):
            land_step(step)
        else:
            step()
