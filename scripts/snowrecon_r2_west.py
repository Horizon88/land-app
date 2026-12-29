"""Replay selected #225 and #279 alternatives for the diagnostic R2 deck."""

import json, hashlib
import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import fiona
import numpy as np
import shapely as sh
from pyogrio.raw import read
from pyproj import Transformer
from shapely.ops import transform

import snowrecon_or_gaps as gaps
import snowrecon_pnw_sweep as pnw
import snowrecon_us_gates as us
import snowrecon_winter_access as winter
from snowrecon_public_contact import public_contact

ROOT = us.ROOT
OUT = gaps.ROOT / "r2-shadow"
DATA = ROOT / "data/snowrecon_us_r2_dossiers"
WORK = Path(os.environ.get("R2_WEST_WORK", "/private/tmp/dossierD"))
NV_PIN = "86d1f7658c35124e42e7ba1b3c1f37fb170a6555"
REFIT = ROOT / "data/snowrecon_us_nrcs_refit.json"
STATES = ("WA", "OR", "NV")


def guard():
    WORK.mkdir(exist_ok=True, parents=True)
    free = min(shutil.disk_usage(p).free for p in (ROOT, WORK))
    used = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if free < 5 * 2**30 or used > 500000000:
        raise RuntimeError("Disk guard")
    return dict(free=free, scratch=used)


def load(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(json.dumps(x, allow_nan=False, ensure_ascii=False, separators=(",", ":")) + "\n")


def nv(path):
    p = ROOT / path
    if p.exists():
        return load(p)
    return json.loads(subprocess.check_output(["git", "show", NV_PIN + ":" + path], cwd=ROOT))


def ids(r):
    return [k.strip() for k in r["parcel"].split("+")]


def selection():
    origin = load(gaps.OUT / "shadow.json")
    for state in ["WA", "OR"]:
        rows = [
            r
            for r in origin["sites"] + origin["cards"]
            if r["state"] == state and r["rungs"][1]["shadow_tier"] in ("pass", "discretion")
        ]
        groups = gaps.sweep.swan.pass_sites(
            [dict(passed=True, parcel="+".join(r["county"] + ":" + k for k in ids(r))) for r in rows]
        )
        selected = []
        for group in groups:
            matches = [r for r in rows if r["county"] + ":" + ids(r)[0] in group]
            r = min(matches, key=lambda r: (len(ids(r)), r["road_m"] if "road_m" in r else 0, r["parcel"]))
            selected.append(dict(r, alternatives=sorted(x["parcel"] for x in matches)))
        yield from sorted(selected, key=lambda r: (len(ids(r)), r["county"], r["parcel"]))
    d = nv("data/snowrecon_us_nv_shadow.json")
    shadow = [r for r in d["rows"] if r["shadow_tier"] == "pass"]
    r = min(shadow, key=lambda r: r["lot_count"])
    fit = next(f for f in d["fits"]["rows"] if f["cell"] == r["cell"] and f["range"] == r["range"])
    yield dict(
        r,
        state="NV",
        fit=fit,
        parcel="+".join(r["parcels"]),
        alternatives=["+".join(x["parcels"]) for x in shadow],
    )


def parts(r):
    if r["state"] == "WA":
        features = load(gaps.WORK / f"{r['cell']}-WA.lots")
        out = []
        for pid in ids(r):
            hits = [
                sh.geometry.shape(f["geometry"])
                for f in features
                if pnw.identify("WA", f["properties"]) == (pnw.county_code(r["county"]), pid)
            ]
            if not hits or not all(sh.equals(h, hits[0]) for h in hits):
                raise ValueError("Parcel ambiguity")
            out.append(hits[0])
        return out
    if r["state"] == "OR":
        card = next(
            x
            for x in load(gaps.ROOT / "east-or/index.json")["rows"]
            if x["snowrecon_id"] == r["snowrecon_id"]
        )
        return [sh.geometry.shape(card["geometry"])]
    card = next(x for x in nv("docs/nevada/terrain_shadow.json")["rows"] if x["parcels"] == ids(r))
    return [sh.geometry.shape(g) for g in card["parcel_shapes"]]


def frame(r):
    crs = 32610 if r["lon"] < -120 else 32611
    return [Transformer.from_crs(a, b, always_xy=True).transform for a, b in [(4326, crs), (crs, 4326)]]


def maintenance(r):
    guard()
    fwd, inv = frame(r)
    p = transform(fwd, sh.union_all(parts(r)))
    bounds = transform(inv, sh.box(*p.buffer(winter.RADIUS).bounds)).bounds
    with patch.object(winter, "WORK", WORK):
        meta, features = winter.source("WSDOT", bounds)
    dist = min((p.distance(transform(fwd, sh.geometry.shape(g))) for g in features), default=None)
    return dict(
        coverage=meta["status"], hits=meta["hits"], radius_m=winter.RADIUS, nearest_published_plowed_m=dist
    )


@lru_cache(None)
def pad(state, designation):
    archive = (pnw.mt.CACHE / "truckee" if state == "NV" else pnw.wa.CACHE) / (state + ".zip")
    if state == "ID":
        archive = pnw.mt.CACHE / "clearwater/id.zip"
    layer, field, where = (
        ("Designation", "Des_Tp", "Des_Tp='WA'")
        if designation
        else ("Fee", "Own_Type", "Own_Type <> 'PVT' OR Own_Type IS NULL")
    )
    meta, _, geoms, _ = read(
        f"/vsizip/{archive}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0{layer}_State_{state}",
        columns=[field],
        where=where,
    )
    return meta["crs"], sh.STRtree(sh.from_wkb(geoms))


def land(r, p):
    state = r["state"]
    local = 32610 if r["lon"] < -120 else 32611
    crs, fee = pad(state, False)
    project = Transformer.from_crs(local, crs, always_xy=True).transform
    back = Transformer.from_crs(crs, local, always_xy=True).transform
    poly = transform(project, p)
    nearby = [transform(back, sh.make_valid(fee.geometries[j])) for j in fee.query(poly.buffer(100))]
    length = public_contact(p, sh.STRtree(nearby), 10)
    other, wild = pad(state, True)
    assert crs == other
    distance = min(
        p.distance(transform(back, wild.geometries[j]))
        for j in wild.query(
            poly,
            predicate="dwithin",
            distance=poly.distance(wild.geometries[wild.nearest(poly)]) * 1.1 + 100,
        )
    )
    if state == "WA" and r["county"] == "Spokane":
        other, idaho = pad("ID", True)
        assert other == crs
        distance = min(
            [distance]
            + [
                p.distance(transform(back, idaho.geometries[j]))
                for j in idaho.query(poly, predicate="dwithin", distance=distance * 1.1)
            ]
        )
    exact = sh.union_all([p.boundary.intersection(g.boundary) for g in nearby]).length
    return dict(
        public_contact_m=length,
        perimeter_m=p.length,
        inholding=exact >= 0.75 * p.length,
        wilderness_m=distance,
    )


def road(r, p, fwd):
    code = {"NV": "32007", "OR": "41001"}.get(r["state"]) or pnw.county_code(r["county"])
    path = pnw.mt.CACHE / f"tl_2025_{code}_roads.zip"
    with fiona.open("zip://" + str(path), include_fields=["MTFCC"]) as src:
        lines = [
            (p.distance(transform(fwd, sh.geometry.shape(f.geometry))), f.properties["MTFCC"])
            for f in src.filter(bbox=sh.union_all(parts(r)).buffer(0.04).bounds)
            if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
        ]
    distance = min(lines)[0]
    return dict(road_classes=sorted({c for d, c in lines if abs(d - distance) < 1e-5}), tiger_m=distance)


def context(r):
    fwd, inv = frame(r)
    poly = transform(fwd, sh.union_all(parts(r)))
    return dict(
        **land(r, poly), **road(r, poly, fwd), winter=maintenance(r) if r["state"] == "WA" else None
    )


def contexts():
    for r in selection():
        guard()
        target = WORK / (r["parcel"] + ".land")
        if not target.exists():
            save(target, context(r))
        print(r["parcel"], load(target), flush=True)


def replay(ds, r, pad_pixels):
    west = gaps.east.west
    fwd, inv = frame(r)
    poly = sh.union_all([transform(fwd, g) for g in parts(r)])
    w = west.geometry_window(ds, [poly], pad_x=pad_pixels, pad_y=pad_pixels)
    t = ds.window_transform(w)
    z = ds.read(1, window=w)
    inside = west.geometry_mask([poly], z.shape, t, invert=True)
    diag, _ = west.diagnose(z, inside, t.a, "3DEP")
    ev = {}
    ret = west.segment_return(z, inside, t.a, local=poly, dst=t, evidence=ev)
    print(r["parcel"], ret, r["return_15_25_m"], flush=True)
    if abs(ret - r["return_15_25_m"]) > 1e-6:
        raise ValueError("Route mismatch")
    path = [inv(*(t * (x + 0.5, y + 0.5))) for y, x in ev["path"]]
    length = 30 * (len(path) - 1)
    info = west.terrain(ds, poly, r["lat"], r["lon"])
    return dict(
        return_line=dict(polyline=path, length_m=length, vertical_m=ret, grade_pct=100 * ret / length),
        pct_35p=diag["pct_35p"],
        **{k: info[k] for k in ("cat", "tracked", "view_rays", "steep_max_run_m")},
    )


def wa_region(r):
    cell = r["cell"]
    code = pnw.county_code(r["county"])
    group = load(gaps.WORK / f"{cell}-{code}.routed")["ids"]
    gs = [
        sh.geometry.shape(f["geometry"])
        for f in load(gaps.WORK / f"{cell}-WA.lots")
        if pnw.identify("WA", f["properties"]) in {(code, k) for k in group}
    ]
    if len(gs) != len(group):
        raise ValueError("Grid crop")
    return sh.box(*sh.total_bounds(gs))


def terrain_jobs():
    import rasterio
    from rasterio.warp import reproject, Resampling
    from itertools import groupby

    with gaps.env(), rasterio.Env(GDAL_HTTP_MAX_RETRY="1", GDAL_HTTP_TIMEOUT="30"):
        for (state, county, cell), group in groupby(
            selection(), lambda r: (r["state"], r["county"], r.get("cell"))
        ):
            guard()
            todo = [r for r in group if not (WORK / (r["parcel"] + ".terrain")).exists()]
            if not todo:
                continue
            r = todo[0]
            print(state, county, cell, flush=True)
            try:
                if state == "WA":
                    region = wa_region(r)
                    with patch.object(
                        pnw.mt, "CRS", 32610 if region.centroid.x < -120 else 32611
                    ), pnw.terrain(region) as ds:
                        for row in todo:
                            save(WORK / (row["parcel"] + ".terrain"), replay(ds, row, 2))
                else:
                    fwd, _ = frame(r)
                    # Replay the full original grid. GDAL's bilinear samples depend on the warp extent.
                    if state == "OR":
                        left, y, X, top = transform(
                            fwd, sh.box(*gaps.east.WINDOWS[county]).buffer(0.06)
                        ).bounds
                        step = 20
                    else:
                        box = sh.box(*gaps.sweep.bounds(r["fit"]))
                        x, y, X, Y = transform(fwd, box).bounds
                        left, y, X, top = (
                            np.floor(x / 10) * 10 - 2000,
                            np.floor(y / 10) * 10 - 2000,
                            np.ceil(X / 10) * 10 + 2000,
                            np.ceil(Y / 10) * 10 + 2000,
                        )
                        step = 10
                    grid = rasterio.transform.from_origin(left, top, step, step)
                    z = np.full(
                        (int(np.ceil((top - y) / step)), int(np.ceil((X - left) / step))), np.nan, "f4"
                    )
                    with rasterio.open(pnw.dem("n45w118" if state == "OR" else "n41w116")) as src:
                        reproject(
                            rasterio.band(src, 1),
                            z,
                            dst_transform=grid,
                            dst_crs=32611,
                            init_dest_nodata=False,
                            resampling=Resampling.bilinear,
                        )
                    with rasterio.MemoryFile() as mem:
                        with mem.open(
                            driver="GTiff",
                            height=z.shape[0],
                            width=z.shape[1],
                            count=1,
                            dtype="float32",
                            crs=32611,
                            transform=grid,
                            nodata=np.nan,
                        ) as ds:
                            ds.write(z, 1)
                        with mem.open() as ds:
                            save(
                                WORK / (r["parcel"] + ".terrain"), replay(ds, r, 2 if state == "OR" else 4)
                            )
            except (rasterio.errors.RasterioIOError, ValueError) as error:
                print("partial", error, flush=True)


try:
    import snowrecon_r2_dossier as shared
except ModuleNotFoundError as exc:
    if exc.name != "snowrecon_r2_dossier":
        raise
    import snowrecon_r2_dossier_west_vendor as shared


def superseded(refit, cell):
    if not refit or not refit["accepted"]:
        return False
    if refit["rule"] != "R0" or refit["D_star"] != us.D_STAR or refit["radius_km"] != us.CFG["radius_km"]:
        raise ValueError("Unexpected calibration")
    data = next(r for r in refit["nevada"]["cells"] if r["cell"] == cell)
    return data["after"]["floor_m"] is not None


def snow(r):
    state = r["state"]
    lat, lon = r["lat"], r["lon"]
    crests = {"cascades": gaps.CREST}
    if state == "NV":
        f = r["fit"]
        lat, lon = f["lat"], f["lon"]
        crest = r["range"]
        crests.update(nv("data/snowrecon_us_nv_shadow.json")["fits"]["r1_proxy"])
        expected = {k: gaps.ledger.diagnostic(f[k]) for k in ("R0", "R1", "R2")}
    else:
        crest = r["crest"]
        original = (
            r["R0"]["fit"] if state == "WA" else load(gaps.ledger.LEDGER)["cards"][r["snowrecon_id"]]["R0"]
        )
        expected = dict(R0=gaps.ledger.diagnostic(original), **{v["rung"]: v["fit"] for v in r["rungs"]})
    with patch.dict(us.CFG["diagnostics"]["crests"], crests):
        info = shared.snow(lat, lon, state, crest, expected)
    match = next(
        (
            x
            for x in load(ROOT / "data/snowrecon_us_snodas_truth_west.json")["rows"]
            if x["id"] == r["parcel"] and (x["lat"], x["lon"]) == (r["lat"], r["lon"])
        ),
        None,
    )
    info.update(
        fit_lat=lat,
        fit_lon=lon,
        snodas_floor_m=match["snodas_floor_m"] if match else None,
        snodas_status=(
            ("extrapolated" if match["extrapolated"] else "available") if match else "not_available"
        ),
    )
    if state != "NV":
        info["r1_result"] = r["rungs"][0]["shadow_tier"]
    return info


def refit():
    if REFIT.exists():
        return load(REFIT)
    # Reviewed hand-off predating the merge of the runner branch.
    return json.loads(
        subprocess.check_output(
            ["git", "show", "9d92351adb6b47be8d5154e6f007224e8bcefe15:data/snowrecon_us_nrcs_refit.json"],
            cwd=ROOT,
        )
    )


def build(r, n, update):
    state = r["state"]
    ctx = load(WORK / (r["parcel"] + ".land"))
    pieces = parts(r)
    fwd, _ = frame(r)
    parcels = [
        dict(id=k, county=r["county"], acres=transform(fwd, g).area / us.ACRE)
        for k, g in zip(ids(r), pieces)
    ]
    info = snow(r)
    info.update(r0_comparison=info["r0_status"], r0_vertical_m=None, r0_margin_m=None)
    if state == "NV":
        v = r["shadow"]
        days = v["days_without_refill"]
        decision = r["shadow_tier"]
        obsolete = superseded(update, r["cell"])
        info.update(refit_status=update["status"], cell=r["cell"])
    else:
        v = r["rungs"][1]
        days = v["capacity_days"]
        decision = v["shadow_tier"]
        obsolete = False
    vertical = v["vert_above_floor_m"]
    ski = v["ski_ac_above_floor"]
    assert days == us.capacity(ski, vertical, "private_tracked")["days_without_refill"]
    target = WORK / (r["parcel"] + ".terrain")
    terrain = (
        load(target)
        if target.exists()
        else dict(
            return_line=dict(vertical_m=r["return_15_25_m"], polyline=None, length_m=None, grade_pct=None),
            pct_35p=None,
            steep_max_run_m=None,
            cat=None,
            tracked=None,
            view_rays=None,
        )
    )
    terrain.update(
        vertical_above_floor_m=vertical,
        relief_m=r["drop"],
        ski_ac=ski,
        model="private_tracked",
        laps_per_day=us.CFG["laps"],
        days_without_refill=days,
        at_least_3_days=days >= 3,
        at_least_5_days=days >= 5,
    )
    if v["shortfall"]:
        terrain.update(shortfall=v["shortfall"])
    road_m = r.get("road_m", ctx["tiger_m"])
    assert abs(ctx["tiger_m"] - road_m) < 0.001
    service = ctx["winter"]
    access = dict(
        winter_status=(
            "published_service_nearby"
            if service and service["nearest_published_plowed_m"] is not None
            else "unknown"
        ),
        road_m=road_m,
        road_classes=ctx["road_classes"],
        search_radius_m=winter.RADIUS if service else None,
        sources=(
            [
                dict(
                    source="WSDOT",
                    status=service["coverage"],
                    hits=service["hits"],
                    distance_m=service["nearest_published_plowed_m"],
                )
            ]
            if service
            else []
        ),
        nearest_published_plowed_m=service["nearest_published_plowed_m"] if service else None,
    )
    source = (
        "data/snowrecon_us_nv_shadow.json" if state == "NV" else "docs/snowrecon_us/or-gaps/shadow.json"
    )
    sources = dict(
        source=source,
        source_sha256=(
            us.file_digest(ROOT / source)
            if (ROOT / source).exists()
            else hashlib.sha256(
                subprocess.check_output(["git", "show", NV_PIN + ":" + source], cwd=ROOT)
            ).hexdigest()
        ),
        parcels={
            "WA": "#225 Washington statewide parcel geometry",
            "OR": "#164 Baker geometry",
            "NV": "#279 NDWR Elko geometry",
        }[state]
        + ". Projected UTM area / 4046.8564224.",
        snow="Shared station ladder and #235 leave-one-out. GHCN complete winter years and nearest R0 SNTL SNWD and WTEQ intervals."
        + (" #279 grid centre and R1 window-centre proxy." if state == "NV" else " #225 parcel centroid."),
        snodas="data/snowrecon_us_snodas_truth_west.json, exact parcel and centroid only. Extrapolations are diagnostic.",
        land="PAD-US 4.0 non-private fee contact at 10 m, inholding at 75% exact boundary. State WA designation distance in metres, including Idaho for Spokane.",
        terrain="USGS 3DEP candidate replay, "
        + ("20" if state == "OR" else "10")
        + " m grid. Whole-site 15–25° fall line, 25° cat and 15° tracked routes. Only supported vertical and private_tracked capacity use R2.",
        access="TIGER 2025 roads. #249 WSDOT straight-line winter service proximity in WA only. Access unknown elsewhere.",
        service_urls=[winter.LAYERS["WSDOT"][0]] if service else [],
    )
    doc = shared.dossier(
        state,
        n,
        parcels=parcels,
        snow=info,
        terrain=terrain,
        access=access,
        land={k: ctx[k] for k in ("public_contact_m", "inholding", "wilderness_m")},
        sources=sources,
        verdict={"pass": "yes", "discretion": "discretion"}[decision],
        binding_gate=v["binding_gate"],
        profile="full" if target.exists() else "partial",
        lat=r["lat"],
        lon=r["lon"],
        superseded_by_r0=obsolete,
        alternatives=r["alternatives"],
    )
    path = DATA / f"{state}-{n}.json"
    save(path, doc)
    neighbors = [sh.geometry.mapping(g.boundary) for g in pieces]
    if state == "WA":
        for f in load(gaps.WORK / f"{r['cell']}-WA.lots"):
            if f["geometry"] and f["properties"]["ORIG_PARCEL_ID"] not in ids(r):
                g = sh.geometry.shape(f["geometry"])
                if g.geom_type in ("Polygon", "MultiPolygon") and g.distance(sh.union_all(pieces)) < 0.01:
                    neighbors.append(sh.geometry.mapping(g.boundary))
    return dict(
        shadow_only=True,
        profile_data=doc,
        r0_comparison=info["r0_status"],
        snowrecon_id="R2-" + state + "-" + "-".join(ids(r)),
        state=state,
        area=r["county"] + ", " + state,
        parcels=ids(r),
        lat=r["lat"],
        lon=r["lon"],
        m2=r["m2"],
        geometry=sh.geometry.mapping(sh.union_all(pieces)),
        neighbors=dict(type="GeometryCollection", geometries=neighbors),
        floor_m=info["fits"]["R2"]["floor_m"],
        se_m=info["fits"]["R2"]["se_m"],
        r0_status=info["r0_status"],
        vertical_m=vertical,
        return_m=r["return_15_25_m"],
        days_without_refill=days,
        road_m=road_m,
        bitterroot=False,
        would_pass_if_R2=doc["would_pass_if_R2"],
        superseded_by_r0=obsolete,
        dossier=path.relative_to(ROOT).as_posix(),
    )


def publish():
    guard()
    update = refit()
    rows = list(selection())
    for state in STATES:
        cards = [build(r, i, update) for i, r in enumerate([x for x in rows if x["state"] == state], 1)]
        save(OUT / (state.lower() + ".json"), dict(shadow_only=True, rows=cards))
        print(state, len(cards), flush=True)


if __name__ == "__main__":
    before = guard()
    contexts()
    terrain_jobs()
    publish()
    print(before, guard())
