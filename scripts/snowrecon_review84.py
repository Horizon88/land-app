"""Compare prior terrain at the audited footprint floors without publishing changes."""

import sys, json, math, re, subprocess, shutil
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import snowrecon_audit82 as b
from snowrecon_audit82 import (
    read,
    save,
    edge,
    gate,
    sh,
    transform,
    np,
    n,
    rb,
    a,
    prev,
    idaho,
    ROOT,
    US,
    DATA,
    us,
    r,
)

OUT = US / "review84"
DATA84 = DATA / "snowrecon_us_review84"
BASE = ROOT / ".west/id84"
audit = read(b.DOC / "audit.json")
flagged = {k: v for k, v in audit.items() if v.get("replay_status")}


def setup(name="review"):
    global W
    W = BASE / name
    for p in [W, OUT, DATA84]:
        p.mkdir(parents=True, exist_ok=True)
    b.W = W
    b.init()
    r.OUT = W


def stations():
    ids = defaultdict(set)
    for k, v in flagged.items():
        ids[v["source"]].update(v["lots"])

    def load(job):
        url, group = job
        field = (
            "PARCELID"
            if url == a.URL["MT"]
            else n.w.KEYS.get(
                next(k for k, val in n.w.URLS.items() if val == url), "PARCEL_ID"
            )
        )
        rows = idaho.m.post(
            url,
            where=field + " IN (" + ",".join(map(repr, group)) + ")",
            outFields=field,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )
        return [(str(x["properties"][field]), x["geometry"]) for x in rows["features"]]

    parts = defaultdict(list)
    with ThreadPoolExecutor(4) as ex:
        for pairs in ex.map(
            load,
            [
                (url, c)
                for url, items in ids.items()
                for c in a.chunks(sorted(items), 60)
            ],
        ):
            for i, g in pairs:
                parts[i].append(sh.make_valid(sh.geometry.shape(g)))
    save(W / "geo", {k: sh.geometry.mapping(sh.union_all(v)) for k, v in parts.items()})


def fits():
    geo = {k: sh.geometry.shape(v) for k, v in read(W / "geo").items()}
    needed = {v["earlier_floor_m"] for v in flagged.values()}
    record = {}
    locator = {}
    for k, v in flagged.items():
        shape = sh.union_all([geo[i] for i in v["lots"]])
        f = gate.site_fit(shape)
        assert all(f[i] == v["fit"][i] for i in ("floor_m", "n", "r2")), (
            k,
            f["floor_m"],
            v["fit"],
        )
        locator.setdefault(v["earlier_floor_m"], shape.centroid)
        record[f["floor_m"]] = f
    print("reproduced", len(flagged), "missing", needed - record.keys(), flush=True)
    with patch.object(
        gate.us.sl, "fetch", lambda name, url: (gate.us.sl.CACHE / name).read_text()
    ):
        for floor in needed - record.keys():
            base = locator[floor]
            # Search nearby station combinations only to identify the exact archived fit.
            for step in range(1, 101):
                for i in range(32):
                    t = math.pi * i / 16
                    f = gate.site_fit(
                        sh.Point(
                            base.x + step * 0.005 * math.cos(t),
                            base.y + step * 0.005 * math.sin(t),
                        )
                    )
                    if f["floor_m"] == floor:
                        record[floor] = f
                        break
                if floor in record:
                    break
    print("unmatched", needed - record.keys(), flush=True)
    save(
        W / "fits",
        {
            str(k): {t: x[t] for t in ["n", "r2", "floor_m", "stations", "status"]}
            for k, x in record.items()
        },
    )


def earlier():
    out = {}
    for name in ["neighbour_evidence", "blocks_ut_nv_id"]:
        for k, x in read(us(name + "/layouts.json")).items():
            for f, v in x["fits"].items():
                if v["status"] == "measured":
                    out[k, float(f)] = v
    for x in read(us("block_meagher/retries.json")):
        if x["result"]["status"] == "measured":
            out[x["lots"], x["floor_m"]] = x["result"]
    for p in [
        us("broadwater5/comparison.json"),
        *sorted((US / "fs-edge/mt-corners").glob("FSE*.json")),
    ]:
        d = read(p)
        for k, v in d["layouts"].items():
            if v["status"] == "measured":
                out[k, d["floor_m"]] = v
    return out


def tier(inp, x):
    result = gate.us.evaluate(inp)
    if gate.steep_discretion(inp, x["cat_clear"], x["return_clear"]):
        return "discretion_with_steep_review"
    if (
        x["cat_clear"]
        and x["return_clear"]
        and {k for k, g in result["gates"].items() if not g["pass"]} == {"steep"}
    ):
        return "steep terrain review"
    return result["tier"]


def compare():
    history = earlier()
    fits = read(W / "fits")
    rows = {}
    ut = json.loads(
        subprocess.check_output(["git", "show", "4a1e871c:data/ut81/review.json"])
    )["data"]
    other = {x.split("|")[-1] for x in ut["others"]}
    for k, v in flagged.items():
        h = v["earlier_floor_m"]
        f = v["fit"]["floor_m"]
        x = history[k, h]
        held = (
            "UsaC • Cascades"
            if v["state"] == "WA"
            else "UsaD • #596" if k in other else None
        )
        row = rows[k] = dict(
            source=v["historic_ref"],
            published=v.get("comparison"),
            travel=v["travel"],
            old=h,
            own=f,
            land=v.get("land", "unresolved"),
            lots=v["lots"],
            delegated=held,
        )
        if held:
            row["classification"] = "delegated"
            continue
        inp = b.raw_inputs(x)
        old = tier(inp, x)
        vert = x["vertical_m"]
        revised = max(0, min(inp.get("drop", math.inf), vert + h - f))
        new = tier(dict(inp, vert_above_floor_m=revised), x)
        ok = {"pass", "steep terrain review"}
        outcome = "unchanged"
        if new in ok and old not in ok:
            outcome = "fail_to_pass_candidate"
        elif new not in ok and old in ok:
            outcome = "pass_to_fail"
        elif new == "discretion_with_steep_review" and old != new:
            outcome = "to_M1_discretion"
        row.update(
            before=old,
            after=new,
            classification=outcome,
            return_m=x["return_m"],
            days=x["days"],
            old_vertical_m=vert,
            vertical_m=revised,
            relief_m=inp.get("drop"),
            road_m=x["road_m"],
            cat=x["cat_clear"],
            descent=x["return_clear"],
            run_m=x["steep_max_run_m"],
            margin_m=revised - 150,
        )
    assert len(rows) == 1595
    flips = {
        k: v
        for k, v in rows.items()
        if v["classification"] not in ("unchanged", "delegated")
    }
    print(
        Counter(v["classification"] for v in rows.values()),
        Counter((v.get("before"), v.get("after")) for v in flips.values()),
    )
    print([(k, v["classification"], v["published"]) for k, v in flips.items()][:18])
    print(
        "published",
        [
            (k, v.get("before"), v.get("after"))
            for k, v in rows.items()
            if v["published"]
        ],
    )
    save(W / "comparison", rows)


def land():
    blocks = read(b.DOC / "blocks.json")
    out = {}
    for k, v in blocks["layouts"].items():
        if v["decision"] != "review":
            continue
        layers = {
            blocks["ledger"][i]["pid"]: blocks["ledger"][i]["sources"]
            for i in v["objects"]
        }
        assert all(
            set(x) == {"pad", "sma", "state"} and a.m.permitted(x)
            for x in layers.values()
        )
        assert not v["fragments"] and not v["measurement"]["missing"]
        out[k] = dict(
            lots=v["lots"],
            sources=layers,
            maximum_m=max(
                max(z["width_m"], z["depth_m"])
                for x in layers.values()
                for z in x.values()
            ),
            grid=blocks["grids"][v["grid"]]["info"]["sha256"],
            reason="Within 5 m on all layers. Existing private clip retained. No lot drop or new survey trim needed. Affiliation unresolved.",
            decision="review",
            travel=v["travel_km"],
            fit=v["fit"],
            shape=v["shape"],
            recorded_class=v["recorded_class"],
            handoff=blocks["handoff"],
        )
    assert len(out) == 57
    save(W / "land", out)
    ids = read(us("close66/396.json"))["roots"]
    data = a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID",
        outSR=4326,
        f="geojson",
        geometryPrecision=9,
    )
    geo = {
        x["properties"]["PARCELID"]: sh.geometry.shape(x["geometry"])
        for x in data["features"]
    }
    assert set(geo) == set(ids)
    p = sh.union_all(list(geo.values()))
    f = gate.site_fit(p)
    old = read(us("close66/outcomes.json"))["396"]
    print("MT-U08", ids, f["n"], f["r2"], p.centroid, flush=True)
    save(
        W / "u08",
        dict(
            source=b.source(us("close66/396.json")),
            service=a.URL["MT"],
            lots=ids,
            fit=f,
            archived=old,
            travel=audit["MT-U08"]["travel"],
            reason="Geocodes in rank 396 verified individually at MT DNRC. Pair and single outcomes retained separately.",
        ),
    )


def ladder():
    from pyproj import Transformer
    from snowrecon_lidar_ept_path import MT, TNM

    reg = read(b.DOC / "regional.json")
    out = {}
    for k, grid in reg["missing_grids"].items():
        box = ",".join(
            map(
                str,
                Transformer.from_crs(
                    grid["epsg"], 4326, always_xy=True
                ).transform_bounds(*grid["bounds"]),
            )
        )
        checks = {}
        for label in [
            "Digital Elevation Model (DEM) 1 meter",
            "Lidar Point Cloud (LPC)",
            "MT",
        ]:
            for attempt in range(3):
                try:
                    rb.disk()
                    if label == "MT":
                        j = idaho.m.post(
                            MT,
                            geometry=box,
                            geometryType="esriGeometryEnvelope",
                            inSR=4326,
                            spatialRel="esriSpatialRelIntersects",
                            returnGeometry="false",
                            outFields="ProjectName,CollectionStatus",
                        )
                        checks[label] = [
                            x["attributes"]["ProjectName"] for x in j["features"]
                        ]
                    else:
                        resp = rb.checked(
                            TNM,
                            params=dict(
                                bbox=box, datasets=label, max=500, outputFormat="JSON"
                            ),
                            timeout=45,
                        )
                        resp.raise_for_status()
                        j = resp.json()
                        assert j["total"] == len(j["items"])
                        checks[label] = sorted(
                            {x["downloadURL"].split("/")[-1] for x in j["items"]}
                        )
                    break
                except Exception as ex:
                    checks[label] = dict(error=type(ex).__name__, attempts=attempt + 1)
        print(k, str(checks)[:440], flush=True)
        v = reg["layouts"][k]
        out[k] = dict(
            lots=v["lots"],
            travel=v["travel_km"],
            checks=checks,
            missing=grid["missing"],
            decision="pending_lidar",
            grid=grid,
            services=[TNM, MT],
        )
    save(W / "coverage", out)


def grass():
    setup("grass")


def rings():
    source = read(US / "sweetgrass/close.json")["neighbors"]
    ids = list(source)
    b.resort(ids, "first10")
    with patch.object(
        prev, "scope", lambda: {"MT-" + i: [i] for i in ids}
    ), patch.object(prev, "ladder", lambda f: {}):
        prev.roots()
    b.ring()
    g = read(W / "base")
    second = {
        v["pid"]
        for i in g
        for v in read(W / "MT.work" / (i + ".ring")).values()
        if v.get("pid")
        and re.fullmatch("[0-9]{17}", v["pid"])
        and v["pid"] != "99999999999999999"
    } - set(ids)
    print("second", len(second), flush=True)
    b.resort(sorted(second), "second10")
    save(W / "checks10", {**read(W / "first10"), **read(W / "second10")})


def blocks():
    if W.name == "grass":
        census = read(US / "sweetgrass/close.json")["neighbors"]
        private = {
            i
            for i, v in read(W / "base").items()
            if census[v["pid"]]["prop_type"] in ("Vacant Land", "Improved Property")
        }
        with patch.object(prev, "focus", lambda: private.copy()):
            b.extend()
    else:
        b.extend()
    ids = {v["pid"] for v in read(W / "MT.geo").values()}
    checks = read(W / "checks10") if (W / "checks10").exists() else {}
    if ids - checks.keys():
        b.resort(sorted(ids - checks.keys()), "add10")
        checks.update(read(W / "add10"))
    save(W / "check10", checks)
    b.layer()
    b.layouts()
    b.travel()


def region():
    setup("region")


def dem():
    import requests, os, rasterio

    for tile in sys.argv[sys.argv.index("dem") + 1 :]:
        file = r.source(tile)
        if file.exists():
            continue
        rb.disk()
        url = edge.mt.AWS + tile + "/" + file.name
        h = requests.head(url, timeout=45)
        h.raise_for_status()
        size = int(h.headers["Content-Length"])
        if size + int((W / "bytes").read_text()) > 2**31:
            break
        print(tile, size, flush=True)
        tmp = file.with_suffix(".part")
        tmp.touch()

        def get(off):
            rb.disk()
            end = min(off + 12 * 2**20, size)
            for attempt in range(3):
                try:
                    n.locked_reserve(end - off)
                    with requests.get(
                        url,
                        headers={"Range": f"bytes={off}-{end-1}"},
                        timeout=60,
                        stream=True,
                    ) as resp:
                        assert (
                            resp.status_code == 206
                            and resp.headers["Content-Range"]
                            == f"bytes {off}-{end-1}/{size}"
                        )
                        with tmp.open("rb+") as f:
                            assert os.pwrite(f.fileno(), resp.content, off) == end - off
                    return
                except requests.RequestException:
                    if attempt == 2:
                        raise

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(get, range(0, size, 12 * 2**20)))
        with rasterio.open(tmp) as src:
            assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        tmp.replace(file)
    return


def candidates():
    tree = a.surfaces("MT")[0]
    led = read(W / "ledger")
    for i, v in led.items():
        if "sources" not in v:
            continue
        p = sh.from_wkb(a.land("MT", i)["private"])
        v["nf_m"] = p.distance(tree.geometries[tree.nearest(p)])
    save(W / "ledger", led)
    rows = read(W / "layouts")
    checks = read(W / "check10")
    ranks = {}
    if W.name == "grass":
        names = {
            k: v["parcel"]
            for k, v in read(US / "sweetgrass/sweetgrass.json")["lots"].items()
        }
        cited = {
            b.key([names[n] for n in name.split("-")]): name
            for name in read(US / "sweetgrass/close.json")["layouts"]
        }
    else:
        cited = {}
        ranks = {
            i: next(
                f["properties"]["rank_m"]
                for f in read(W / "pool")
                if f["properties"]["id"] == k
            )
            for i, k in read(W / "selected").items()
        }
    for k, v in rows.items():
        group = v["objects"]
        v["rank_m"] = max(ranks.get(i, 0) for i in v["lots"])
        if any(checks[i]["land"] == gate.EXCLUDED for i in v["lots"]):
            v["reason"] = gate.EXCLUDED
        elif b.key(v["lots"]) in cited:
            v["reason"] = "cited #404 " + cited[b.key(v["lots"])]
        elif not v["boundary_ok"]:
            v["reason"] = "boundary review"
        elif v["fit"]["status"] != "qualified":
            v["reason"] = v["fit"]["status"]
        elif not any(
            led[i]["nf_m"] <= 5
            and led[i]["sma_forest_m"] is not None
            and led[i]["sma_forest_m"] <= 5
            for i in group
        ):
            v["reason"] = "no dual federal edge within 5 m"
    eligible = sorted(
        [k for k, v in rows.items() if v["reason"] == "queued"],
        key=lambda k: (-rows[k]["rank_m"], -len(rows[k]["lots"]), k),
    )
    first = {}
    for k in eligible:
        first.setdefault(rows[k]["block"], k)
    selected = (
        []
        if W.name == "residual"
        else list(dict.fromkeys([*first.values(), *eligible]))[:10]
    )
    shapes = read(W / "shapes")
    jobs = {}
    for k in eligible:
        v = rows[k]
        if k not in selected:
            v["reason"] = "outside ten-layout limit"
            continue
        v["grid"] = "grid-" + str(v["block"])
    for c in sorted({rows[k]["grid"] for k in selected}):
        q = sh.union_all(
            [sh.geometry.shape(shapes[k]) for k in selected if rows[k]["grid"] == c]
        )
        jobs[c] = n.row(c, q)
    print(Counter(v["reason"] for v in rows.values()), list(jobs), flush=True)
    save(W / "jobs", jobs)
    save(W / "layouts", rows)


def measure():
    rows = read(W / "layouts")
    a.e.setup()
    n.audit.guard = rb.disk
    for c, job in read(W / "jobs").items():
        if not (W / (c + ".info")).exists():
            n.audit.metadata(job)
            urls = read(W / (c + ".json"))
            if urls and not any(re.search(r"Phase[_ ]?6|QL2", u, re.I) for u in urls):
                b.window(c)
        if not (W / (c + ".identity")).exists() or read(W / (c + ".info"))["missing"]:
            for v in rows.values():
                if v.get("grid") == c:
                    v.pop("grid")
                    v["reason"] = "pending_lidar • missing native grid or two controls"
        shutil.rmtree(W / ("tiles-" + c), ignore_errors=True)
    save(W / "layouts", rows)
    b.replay()
    b.corners()
    b.exposure()


def relief():
    import csv, io, zipfile, rasterio as rio
    from rasterio.warp import reproject, Resampling
    from rasterio.features import shapes
    from scipy import ndimage as ndi

    path = ROOT / ".west/park77/gnis.zip"
    url = "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_MT_Text.zip"
    if not path.exists():
        path = W / "gnis.zip"
        response = rb.checked(url, timeout=60)
        response.raise_for_status()
        path.write_bytes(response.content)
    with zipfile.ZipFile(path).open("Text/DomesticNames_MT.txt") as file:
        (feature,) = [
            x
            for x in csv.DictReader(io.TextIOWrapper(file, "utf-8-sig"), delimiter="|")
            if x["feature_name"] == "Crazy Mountains" and x["feature_class"] == "Range"
        ]
    point = sh.Point(float(feature["prim_long_dec"]), float(feature["prim_lat_dec"]))
    x, y = edge.xy(point.x, point.y)
    t = rio.Affine(100, 0, x - 60000, 0, -100, y + 60000)
    z = np.full((1200, 1200), np.nan, dtype=np.float32)
    for tile in ("n46w111", "n47w111"):
        with rio.open(r.source(tile)) as src:
            reproject(
                rio.band(src, 1),
                z,
                dst_transform=t,
                dst_crs=5070,
                dst_nodata=np.nan,
                init_dest_nodata=False,
                resampling=Resampling.bilinear,
            )
    local = ndi.maximum_filter(z, 41) - ndi.minimum_filter(z, 41)
    terrain = (z >= 1900) & (local >= 350) & np.isfinite(z)
    labels, _ = ndi.label(ndi.binary_closing(terrain, iterations=5))
    label = labels[600, 600]
    assert label
    area = ndi.binary_fill_holes(labels == label)
    mask = sh.union_all(
        [
            sh.geometry.shape(g)
            for g, v in shapes(area.astype("uint8"), mask=area, transform=t)
        ]
    )
    polygon = mask.buffer(3000).simplify(50)
    assert polygon.covers(
        transform(edge.xy, sh.geometry.shape(r.CAL["corridor"]["line"]))
    )
    target = read(b.OUT / "windows.json")
    pending = {}
    hits = []
    for k, v in target.items():
        i, j = map(int, k.split("_"))
        if sh.box(i * 12000, j * 12000, (i + 1) * 12000, (j + 1) * 12000).intersects(
            polygon
        ):
            hits.append(k)
            v["group"] = "Crazy"
        if "reason" in v:
            pending[k] = v
    print(
        "boundary",
        mask.area / 1e6,
        len(hits),
        [k for k in hits if k in pending],
        flush=True,
    )
    save(
        DATA84 / "crazy.geojson",
        dict(
            type="Feature",
            geometry=sh.geometry.mapping(transform(edge.ll, polygon)),
            properties=dict(
                gnis=feature["feature_id"],
                name=feature["feature_name"],
                gnis_source=url,
                dem=["n46w111", "n47w111"],
                method="Connected terrain at least 1900 m with 350 m local relief on a 41 by 41 grid of 100 m cells. Five closing iterations, interior holes filled and 3 km foothill buffer. Search ordering only.",
                intersecting=hits,
            ),
        ),
    )
    save(W / "target", dict(tasks=pending))


def scan_setup():
    r.W = BASE / "region"
    r.setup()


def scan():
    from multiprocessing import get_context

    if not (W / "nodes").exists():
        with patch.object(r, "OUT", W):
            r.schedule()
    if not (W / "scan.so").exists():
        subprocess.run(
            [
                "clang++",
                "-isysroot",
                "/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk",
                "-std=c++17",
                "-O3",
                "-shared",
                "-fPIC",
                "scripts/snowrecon_gate74.cpp",
                "-o",
                str(W / "scan.so"),
            ],
            check=True,
        )
    tasks = read(W / "target")["tasks"]
    priority = [
        "Crazy",
        "Castle / Little Belt / Big Snowy / Highwood",
        "Absaroka-Beartooth",
        "Southwest",
        "Front",
        "Other MT",
    ]
    for folder in BASE.glob("batch*/dem"):
        for p in folder.glob("*.tif"):
            if not (W / "dem" / p.name).exists():
                (
                    (W / "dem" / p.name).hardlink_to(p)
                    if hasattr(Path, "hardlink_to")
                    else __import__("os").link(p, W / "dem" / p.name)
                )
    with get_context("forkserver").Pool(4, initializer=scan_setup) as pool:
        for group in priority:
            jobs = [
                (k, v["tiles"])
                for k, v in tasks.items()
                if v["group"] == group
                and not (W / "windows" / k).exists()
                and all(r.source(t).exists() for t in v["tiles"])
            ]
            print(group, len(jobs), flush=True)
            list(pool.imap_unordered(r.scan, jobs))


def batch2():
    setup("batch2")


def batch3():
    setup("batch3")


def batch4():
    setup("batch4")


def affiliate():
    ledger = read(W / "ledger")
    ids = set(read(W / "check10"))
    g = sh.union_all([sh.from_wkb(v["original"]) for v in read(W / "MT.geo").values()])
    areas = [
        (label, p, "MT")
        for label, p in idaho.maps()
        if p.area and p.distance(g) <= 100000 and p.intersects(a.state("MT"))
    ]
    refs = idaho.parallel(idaho.reference, areas)
    pairs = {
        (name, address)
        for _, group in refs
        for name, address in group
        if name and address
    }
    common = {}
    for group in a.chunks(sorted(ids), 60):
        for feat in b.fetchlots(group):
            z = feat["properties"]
            pair = idaho.identity("MT", z)
            common[z["PARCELID"]] = dict(
                full_tuple_available=bool(all(pair)), full_tuple_match=pair in pairs
            )
    print(
        "operating",
        [(x["area"], x["status"], x.get("parcels")) for x, y in refs],
        Counter(v["full_tuple_match"] for v in common.values()),
        flush=True,
    )
    checks = read(W / "check10")
    for i, x in common.items():
        checks[i].update(x)
        if x["full_tuple_match"]:
            checks[i]["land"] = gate.EXCLUDED
    save(W / "check10", checks)
    save(W / "operating", [x for x, y in refs])


def queue():
    with patch.object(b, "OUT", DATA84):
        b.queue()


def extra():
    setup("residual")
    shutil.copy(BASE / "region" / "target", W / "target")
    folder = DATA84 / "residual"
    folder.mkdir(exist_ok=True)
    with patch.object(b, "OUT", folder):
        b.queue()
    if (W / "pool").exists():
        query()
        sites()
        save(folder / "intersections.json", read(W / "intersections"))


def query():
    b.query()


def sites():
    b.anchors()


def property_flags(d):
    for row in d["layouts"].values():
        row["property_flags"] = {
            lot: {key: d["checks"][lot].get(key) for key in ("built", "high_value")}
            for lot in row["lots"]
        }


def report_blocks():
    d = b.evidence()
    property_flags(d)
    d.update(
        corners=read(W / "corners"),
        operating=read(W / "operating"),
        empty=read(W / "empty"),
    )
    for k, v in d["layouts"].items():
        if v["land"] == gate.EXCLUDED:
            v.update(
                decision=gate.EXCLUDED,
                exclusion="Operating footprint, resort control or full operating-parcel tuple match.",
            )
        elif v["reason"].startswith("cited"):
            v["decision"] = v["reason"]
        if v["reason"].startswith("pending_lidar"):
            c = "grid-" + str(v["block"])
            info = read(W / (c + ".info")) if (W / (c + ".info")).exists() else {}
            v.update(
                attempted_grid=c, grid_missing_cells=info.get("missing"), grid_info=info
            )
        if "measurement" in v:
            v[
                "shape"
            ] += f" Federal edge gap {min(d['ledger'][i]['nf_m']for i in v['objects'])} m. One recorded group. Base-to-road gap {v['measurement']['base_road_m']} m."
    d["layouts"] = dict(
        sorted(
            d["layouts"].items(),
            key=lambda item: (
                item[1]["land"] == gate.EXCLUDED,
                "measurement" not in item[1],
                item[1].get("under_150_m", 0),
            ),
        )
    )
    if W.name == "grass":
        close = read(US / "sweetgrass/close.json")
        d["first"] = {
            i: x for i, x in close["neighbors"].items() if x["basis"] != "benchmark"
        }
        d["second"] = list(read(W / "second10"))
        d["references"] = {
            i: dict(
                gates=close["layouts"][i]["gates"],
                source="docs/snowrecon_us/sweetgrass/close.json",
            )
            for i in ("base-east", "base-north-west")
        }
        d["benchmark"] = read(b.DOC / "regional.json")["benchmark"]
    save(OUT / (W.name + ".json"), d)


def review():
    rows = read(W / "comparison")
    controls = json.loads(
        subprocess.check_output(["git", "show", "7761b48c:data/ut81/review.json"])
    )["data"]
    excluded = (
        set(controls["cache"]["lots"])
        | {i for group in controls["excluded"].values() for i in group}
        | set(idaho.YC)
    )
    for k, v in rows.items():
        if excluded.intersection(v["lots"]) or v["land"] == gate.EXCLUDED:
            v["land"] = gate.EXCLUDED
            v["exclusion"] = (
                "Cited operating resort or club lot in #596, #600 or the Cache ruling."
            )
        v["labels"] = audit[k]["names"]
        if (
            v.get("relief_m") is not None
            and v["old_vertical_m"] == v["relief_m"]
            and v["own"] > v["old"]
        ):
            v["vertical_upper_m"] = v["relief_m"]
            v["bound"] = (
                "Conservative supported vertical. Prior terrain was relief-limited."
            )
            assert v["classification"] == "unchanged"
    attention = {
        k: v
        for k, v in rows.items()
        if v["classification"] == "pass_to_fail" and v["published"]
    }
    d = dict(
        base="0eae274b756cb237188ff9112e9da5f591a10a20",
        module=idaho.blob(gate.__file__),
        fits=read(W / "fits"),
        counts=Counter(x["classification"] for x in rows.values()),
        attention=attention,
        land=read(W / "land"),
        coverage=read(W / "coverage"),
        u08=read(W / "u08"),
        comparison=dict(
            sorted(
                rows.items(),
                key=lambda kv: (
                    kv[1]["land"] == gate.EXCLUDED,
                    kv[0] not in attention,
                    kv[1]["classification"] != "pass_to_fail",
                ),
            )
        ),
    )
    d["controls"] = [
        dict(lots=x, land=gate.EXCLUDED)
        for x in [
            list(idaho.YC),
            audit["25042535101010000+25042536101010000"]["lots"],
            audit["230120211+231280034"]["lots"],
            list(controls["cache"]["lots"]),
        ]
    ]
    d["u08"]["decision"] = "No qualifying R0 for pair"
    for x in d["coverage"].values():
        x["reason"] = (
            "TNM lists only the previous empty 1 m tile. Phase 6 LPC is a different survey. No independent two-control validation for the state alternatives."
        )
    save(OUT / "review.json", d)


def stage():
    setup("field")
    for f in ["pool", "selected", "intersections", "base", "sources"]:
        shutil.copy(BASE / "region" / f, W / f)


def stats():
    d = read(OUT / "field.json")
    src = BASE / "region"
    groups = defaultdict(Counter)
    windows = read(src / "target")["tasks"]
    done = read(src / "screened")
    bounds = read(DATA84 / "bounds.json")
    proof = bounds["windows"]
    rest = BASE / "residual"
    extra = read(rest / "screened") if (rest / "screened").exists() else {}
    assert not (set(done) & set(extra) or set(proof) & (set(done) | set(extra)))
    done.update(extra)
    for k, v in windows.items():
        g = groups[v["group"]]
        g["scheduled"] += 1
        if k in done:
            v.pop("reason")
            v.update(done[k])
            g["screened"] += 1
            g["kept"] += v["kept"]
        elif k in proof:
            v.update(
                proof[k],
                reason="S2 upper terrain below minimum possible node floor + 150 m",
            )
            g["bounded"] += 1
        else:
            v.update(
                reason="pending 3DEP source",
                missing_tiles=sorted(
                    set(v["tiles"]) - set(bounds["pending"][k]["maxima"])
                ),
            )
            g["pending"] += 1
    save(DATA84 / "windows.json", windows)
    refs = {f["properties"]["id"]: f["properties"]["group"] for f in read(src / "pool")}
    for i, k in read(src / "selected").items():
        g = refs[k]
        groups[g]["private"] += 1
        d["roots"]["MT-" + i].update(group=g, trace=k)
    for k, v in d["layouts"].items():
        g = d["roots"][v["site"]]["group"]
        v["group"] = g
        groups[g]["blocks"] += 1
        if "measurement" in v:
            groups[g]["measured"] += 1
    d.update(
        groups=groups,
        paths=read(src / "intersections"),
        before=1132,
        scans=len(done),
        bounded=len(proof),
        after=1132 + len(done) + len(proof),
        pending=len(windows) - len(done) - len(proof),
        runs={},
    )
    for p in sorted(BASE.iterdir()):
        if not p.is_dir() or not (p / "disk").exists():
            continue
        samples = [
            int(x)
            for f in ["disk", "free"]
            if (p / f).exists()
            for x in (p / f).read_text().split()
        ]
        d["runs"][p.name] = dict(
            meter=int((p / "bytes").read_text()),
            minimum_free=min(samples),
            samples=len(samples),
        )
    d["near"] = {
        k: v["fit"]
        for k, v in {**d["layouts"], **read(OUT / "grass.json")["layouts"]}.items()
        if v["fit"]["status"] == "floor_near_miss"
    }
    print(d["runs"], groups, flush=True)
    save(OUT / "field.json", d)


def bounds():
    import rasterio, requests
    from scipy.spatial import cKDTree

    tasks = read(W / "target")["tasks"]
    missing = {k: v for k, v in tasks.items() if not (W / "windows" / k).exists()}
    tiles = sorted({i for x in missing.values() for i in x["tiles"]})

    def header(t):
        p = W / (t + ".header")
        if p.exists():
            return read(p)
        url = edge.mt.AWS + t + "/USGS_13_" + t + ".tif"
        for attempt in range(3):
            try:
                rb.disk()
                n.locked_reserve(524288)
                resp = requests.get(
                    url, headers={"Range": "bytes=0-524287"}, timeout=35, stream=True
                )
                if resp.status_code != 206:
                    return dict(url=url, http=resp.status_code)
                with rasterio.MemoryFile(resp.content) as f, f.open() as ds:
                    tags = ds.tags(1)
                    d = dict(
                        url=url,
                        etag=resp.headers.get("ETag"),
                        maximum=tags.get("STATISTICS_MAXIMUM"),
                        approximate=tags.get("STATISTICS_APPROXIMATE"),
                        bounds=list(ds.bounds),
                        res=ds.res,
                    )
                    save(p, d)
                    return d
            except Exception as ex:
                if attempt == 2:
                    return dict(url=url, error=type(ex).__name__)

    with ThreadPoolExecutor(6) as ex:
        meta = dict(zip(tiles, ex.map(header, tiles)))
    nodes = read(W / "nodes")
    tree = cKDTree([v[:2] for v in nodes])
    fits = {s: read(a.OUT / (s + ".json"))["fits"] for s in a.STATES}
    lower = np.array([fits[s][i]["floor_m"] for x, y, s, i in nodes])
    proof = {}
    for k, v in missing.items():
        i, j = map(int, k.split("_"))
        pt = ((i + 0.5) * 12000, (j + 0.5) * 12000)
        nearest = tree.query(pt)[0]
        hits = tree.query_ball_point(pt, nearest + 2 * math.hypot(9000, 9000) + 1)
        floor = min(lower[hits])
        maxes = [
            (
                float(meta[t]["maximum"])
                if meta[t].get("maximum") and not meta[t].get("approximate")
                else math.inf
            )
            for t in v["tiles"]
        ]
        if max(maxes) + 1 < floor + 150:
            proof[k] = dict(
                min_node_floor_m=floor, max_terrain_m=max(maxes), tiles=v["tiles"]
            )
    save(DATA84 / "bounds.json", dict(tiles=meta, windows=proof))
    print(
        len(proof),
        Counter(t for k, v in missing.items() if k not in proof for t in v["tiles"]),
        flush=True,
    )


if __name__ == "__main__":
    setup()
    for action in sys.argv[1:]:
        globals()[action]()
        if action == "dem":
            break
