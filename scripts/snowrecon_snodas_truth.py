"""Lane A diagnostic only. Run python scripts/snowrecon_snodas_truth.py.

Uses the #226 geometry-only parcel page cache, NOAA station inventory and
daily depth series. Winter aggregates are resumable in sn.CACHE. Start with
an empty v19 cache when changing a grid, a station set or input vintages.
No raw snow or elevation grids are saved. No Plot Swipe products are written.
"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import time

import numpy as np
import snowrecon_snodas as sn
import snowrecon_mtid_gaps as gaps
import snowrecon_us_gates as us

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/snowrecon_us_snodas_truth.json"
SWEEPS = {"MT": "clearwater/mt-fits", "ID": "id-sweep/fits", "WY": "wy-sweep/fits"}


def read(path):
    return json.loads((ROOT / path).read_bytes())


def sites():
    validation = read("data/snowrecon_us_ladder_validation.json")
    for name, row in validation["controls"].items():
        yield "operating", name, row
    for name, row in validation["bitterroot"]["cards"].items():
        yield "bitterroot", name, dict(row, state="MT")
    for state, path in SWEEPS.items():
        for row in gaps.source(path)["rows"]:
            if row["inside"] and row["floor_m"] is not None:
                yield "calibration", f"{state}-{row['cell']}", dict(row, state=state)
    for row in gaps.source("wy-sweep/idaho/fits")["rows"]:
        if row["inside"] and row["floor_m"] is not None:
            yield "supplement", f"ID-south-{row['cell']}", dict(row, state="ID")
    for name, row in gaps.source("clearwater/fits").items():
        if row["floor_m"] is not None:
            lat, lon = row["center"]
            yield "supplement", "ID-" + name, dict(row, state="ID", lat=lat, lon=lon)
    packet = gaps.source("mtid-gaps/shadow")
    for cell in packet["cells"]:
        state = cell["state"]
        if state not in ("MT", "ID"):
            continue
        groups = packet["summary"]["states"][state]["shadow_sites"]
        for row in cell.get("sites", []):
            if row["shadow_tier"] == "pass":
                (group,) = [g for g in groups if set(row["ids"]) <= set(g)]
                yield "shadow", "+".join(row["ids"]), dict(
                    row, state=state, site="+".join(group), cell=cell
                )
    yield from negatives()


# Pin lane C's station selection while that PR is independent of this one.
# Coordinates and elevations are resolved against the shared NOAA inventory.
CONTROL_SHA = "89e816dcde65a3a37c69712d1fcdf0987ab3adf29e065cb248b9c800aec5ec38"
CONTROLS = {
    "USC00240075": "MT",
    "USC00241938": "MT",
    "USC00106152": "ID",
    "USC00109950": "ID",
    "USC00482415": "WY",
    "USC00480540": "WY",
    "USC00356750": "OR",
    "USC00351897": "OR",
    "USC00452007": "WA",
    "USC00262570": "NV",
    "USC00266791": "NV",
}


def negatives():
    for key, state in CONTROLS.items():
        elev, (lat, lon) = us.coop_inventory()[key]
        yield "negative", key, dict(station_id=key, state=state, lat=lat, lon=lon, base_m=elev)


def index_file(row):
    return sn.CACHE / f"elev-{row['lat']}-{row['lon']}.npy"


def index(site):
    kind, key, row = site
    dest = index_file(row)
    if dest.exists():
        return
    r, c = sn.pixels(row["lat"], row["lon"])
    for attempt in range(4):
        sn.guard()
        try:
            heights = sn.elevations(r, c, pad=attempt)
            break
        except (OSError, ValueError) as exc:
            print(key, exc, flush=True)
            if attempt == 3:
                return False
            time.sleep(2**attempt)
    temp = dest.with_suffix(".pending.npy")
    np.save(temp, heights)
    temp.replace(dest)
    print(kind, key, np.isfinite(heights).sum(), len(r), flush=True)


def prepare():
    sn.CACHE.mkdir(exist_ok=True, parents=True)
    unique = {index_file(s[2]): s for s in sites()}
    with ThreadPoolExecutor(max_workers=3) as pool:
        if False in list(pool.map(index, unique.values())):
            raise RuntimeError("3DEP missing, retry prepare()")


def terrain_file(key):
    return sn.CACHE / f"private-{key}.npz"


def parcel_surface(key, row):
    """Reproject #226's published parcel set on a local 10 m USGS grid."""
    sn.guard()
    path = terrain_file(key)
    if path.exists():
        return
    lots = {}
    for _, fields, feature in gaps.shadow_features(row["cell"]):
        pid = str(feature["properties"].get(fields.split(",")[0]))
        if pid in row["ids"]:
            assert pid not in lots
            lots[pid] = gaps.swan.project(gaps.sh.geometry.shape(feature["geometry"]))
    assert sorted(lots) == sorted(row["ids"])
    poly = gaps.sh.union_all(list(lots.values()))
    box = gaps.transform(gaps.mt.inverse, poly).envelope
    assert abs(poly.area - row["m2"]) < 1
    with gaps.terrain(box) as (ds, _):
        measure = gaps.belt.west.terrain(ds, poly, row["lat"], row["lon"])
        window = gaps.geometry_window(ds, [poly], pad_x=2, pad_y=2)
        dst = ds.window_transform(window)
        z = ds.read(1, window=window, masked=True).filled(np.nan)
        mask = gaps.geometry_mask([poly], z.shape, dst, invert=True)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, abs(dst.e), dst.a))))
        if not np.isfinite(slope[mask]).all() or not np.isfinite(z[mask]).all():
            raise ValueError("3DEP void")
        low, high = us.CFG["ski_degrees"]
        ski = mask & (slope >= low) & (slope <= high)
        # No raster or personal data is cached. Only parcel elevation statistics and route measurements.
        tmp = path.with_suffix(".pending.npz")
        np.savez_compressed(
            tmp,
            base=z[mask].min(),
            top=z[mask].max(),
            ski=np.sort(z[ski]),
            area=abs(dst.a * dst.e),
            steep=measure["steep_sustained"],
            transport=measure["cat"]["feasible"],
            intermediate=measure["return_15_25_m"],
        )
        tmp.replace(path)


def parcels():
    for kind, name, row in sites():
        if kind == "shadow":
            print(name, flush=True)
            parcel_surface(name, row)


def station_fits(key, row):
    if "rungs" in row or "evidence" in row:
        ladder = row.get("rungs") or row["evidence"]
        return {r: {k: ladder[r][k] for k in ("floor_m", "se_m")} for r in ("R0", "R2")}
    path = sn.CACHE / f"ladder-{key}.json"
    if path.exists():
        return json.loads(path.read_bytes())
    sn.guard()
    fits = gaps.ladder(row["lat"], row["lon"], row["state"])["evidence"]
    result = {r: {k: fits[r][k] for k in ("floor_m", "se_m")} for r in ("R0", "R2")}
    if "station_id" in row:
        excluded = set(CONTROLS)
        station_set = us.station_ladder(
            row["lat"], row["lon"], row["state"], gaps.crest(row["lat"], row["lon"])
        )["R2"]["stations"]
        held_out = us.fitted([s for s in station_set if s["id"] not in excluded])
        result["R2_holdout"] = {k: held_out[k] for k in ("floor_m", "se_m")}
    if "floor_m" in row:
        result["R0"] = {k: row[k] for k in ("floor_m", "se_m")}
    path.write_text(json.dumps(result))
    return result


def stations():
    for _, key, row in sites():
        station_fits(key, row)
        print(key, flush=True)


def vertical(base, top, floor):
    if floor is None or base is None or top is None:
        return None
    return max(0.0, top - max(base, floor))


def private_outcome(parcel, height, drop, gates):
    eligible = (
        None
        if height is None
        else float(np.count_nonzero(parcel["ski"] >= height) * parcel["area"] / us.ACRE)
    )
    measured = dict(
        road_m=gates["road"]["value"],
        steep_sustained=bool(gates["steep"]["value"]),
        transport=bool(gates["transport"]["value"]),
        return_15_25_m=gates["intermediate"]["value"],
        vert_above_floor_m=drop,
        ski_ac_above_floor=eligible,
        models=us.capacity(eligible, drop),
    )
    relief = float(parcel["top"]) - float(parcel["base"])
    if relief < us.CFG["minimum_vertical_m"]:
        measured["drop"] = relief
    result = us.evaluate(measured)
    return dict(
        diagnostic=True,
        shadow_tier=result["tier"],
        binding_gate=result["binding_gate"],
        ski_ac_above_floor=eligible,
        gates=result["gates"],
    )


def compare(site, snow):
    kind, name, row = site
    lat, lon = row["lat"], row["lon"]
    r, c = sn.pixels(lat, lon)
    z = np.load(index_file(row))
    y = snow[r, c]
    fits = station_fits(name, row)
    model = sn.fit(z, y)
    fits["SNODAS"] = dict(floor_m=model.pop("snodas_floor_m"), **model)
    base, top = row.get("base_m"), row.get("top_m")
    extra = {}
    if kind == "bitterroot":
        base, top = row["low"], row["high"]
    if kind == "negative":
        extra.update(station_snow_days=us.coop_metric(name)["snow_days"])
    if kind == "shadow":
        with np.load(terrain_file(name)) as file:
            terrain = dict(file)
        base, top = float(terrain["base"]), float(terrain["top"])
        extra.update(site=row["site"], source_r2_vertical_m=row["vert_above_floor_m"])
    if kind in ("calibration", "supplement") and np.isfinite(z).any():
        base, top = float(np.nanmin(z)), float(np.nanmax(z))
    for rung, fit in fits.items():
        height = fit["floor_m"]
        drop = vertical(base, top, height)
        fit.update(vert_above_floor_m=drop)
        if kind == "shadow":
            fit.update(private_outcome(terrain, height, drop, row["gates"]))
            if rung == "SNODAS":
                local = dict(
                    row["gates"],
                    steep={"value": bool(terrain["steep"])},
                    intermediate={"value": float(terrain["intermediate"])},
                    transport={"value": bool(terrain["transport"])},
                )
                extra["local_route"] = private_outcome(terrain, height, drop, local)
    keep = np.isfinite(z) & np.isfinite(y)
    return dict(
        diagnostic=True,
        kind=kind,
        id=name,
        state=row["state"],
        lat=lat,
        lon=lon,
        base_m=base,
        top_m=top,
        pixels=len(r),
        rungs=fits,
        **extra,
        samples=[
            [int(i), float(h), int(round(float(d) * len(sn.YEARS)))]
            for i, h, d in zip(r[keep] * sn.WIDTH + c[keep], z[keep], y[keep])
        ],
    )


def calibration(rows, bracketed=False, supplement=False):
    pairs = [
        (r["rungs"]["R0"]["floor_m"], r["rungs"]["SNODAS"]["floor_m"])
        for r in rows
        if (r["kind"] == "calibration" or (supplement and r["kind"] == "supplement"))
        and r["rungs"]["SNODAS"]["floor_m"] is not None
        and (not bracketed or not r["rungs"]["SNODAS"]["extrapolated"])
    ]
    if not pairs:
        return dict(n=0, bias_m=None, rmse_m=None)
    x, y = np.array(pairs).T
    result = dict(n=len(x), bias_m=float(np.mean(y - x)), rmse_m=float(np.mean((y - x) ** 2) ** 0.5))
    if len(x) > 1 and np.ptp(x) and np.ptp(y):
        slope, intercept = np.polyfit(x, y, 1)
        result.update(
            slope=float(slope), intercept_m=float(intercept), r2=float(np.corrcoef(x, y)[0, 1] ** 2)
        )
    return result


def validation(rows, rung, bracketed=False):
    result = {}
    for kind, error in [("operating", "false_negatives"), ("negative", "false_positives")]:
        errors, unknown = [], []
        n = 0
        for row in rows:
            if row["kind"] != kind:
                continue
            n += 1
            f = row["rungs"][rung]
            base, height, se = row["base_m"], f["floor_m"], f["se_m"]
            if (
                base is None
                or height is None
                or (kind == "operating" and se is None)
                or (bracketed and f.get("extrapolated"))
            ):
                unknown.append(row["id"])
            elif base < height - se if kind == "operating" else base > height:
                errors.append(row["id"])
        result[kind] = dict(
            total=n,
            evaluated=n - len(unknown),
            unverified=unknown,
            **{error: len(errors), "ids": errors},
        )
    return result


def summarize(rows):
    shadow = [r for r in rows if r["kind"] == "shadow"]
    summary = {}
    for state in ("MT", "ID"):
        group = [r for r in shadow if r["state"] == state]
        summary[state] = dict(sites=len({r["site"] for r in group}), rows=len(group))
        for rung in ("R0", "R2", "SNODAS"):
            passed = [r for r in group if r["rungs"][rung]["shadow_tier"] == "pass"]
            summary[state][rung] = dict(
                combinations=Counter(r["rungs"][rung]["shadow_tier"] for r in group),
                distinct_pass_sites=len({r["site"] for r in passed}),
                bracketed_pass_sites=len(
                    {r["site"] for r in passed if not r["rungs"][rung].get("extrapolated")}
                ),
            )
    return dict(
        calibration=calibration(rows),
        bracketed_calibration=calibration(rows, True),
        including_idaho_backups=calibration(rows, supplement=True),
        validation={r: validation(rows, r) for r in ("R0", "R2", "SNODAS")},
        negative_holdout=validation([r for r in rows if r["kind"] == "negative"], "R2_holdout")[
            "negative"
        ],
        bracketed_validation=validation(rows, "SNODAS", True),
        local_route_sensitivity=Counter(r["local_route"]["shadow_tier"] for r in shadow),
        shadow=summary,
        bitterroot={r["id"]: r["rungs"]["SNODAS"] for r in rows if r["kind"] == "bitterroot"},
    )


def publish(rows, disk, negative_sha):
    from snowrecon_inputs import stamped

    source = dict(
        product="NOAA/NSIDC G02158 masked SNODAS 1036 modeled snow layer thickness",
        url_pattern=sn.URL,
        example_url=sn.url(sn.date(2024, 1, 1)),
        example_sha256="ef73eaaf9bff0ccf8513abd47e0b285da5a0b450721b7a55ef8c97c99a217512",
        years=sn.YEARS,
        days=sum(len(list(sn.days(y))) for y in sn.YEARS),
        metric="Mean count per winter of daily 06 UTC depth >= 500 mm (50 cm). "
        "December through March only. Exclude pixels missing any day.",
        elevation=sn.DEM,
        radius_m=5000,
        target_days=113.24,
        negative_controls_sha256=negative_sha,
        negative_series="https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/{id}.dly",
    )
    data = dict(
        diagnostic=True,
        source=source,
        disk=disk,
        method=[
            "10 by 10 bilinear 3DEP samples per 1/120 degree pixel. Pixel centres within 5 km. "
            "Samples are [western subset row times 6935 plus column, mean metres, total qualifying days]. "
            "Subset starts at G02158 row 420, column 0.",
            "OLS snow days on elevation. Positive slopes only. SE is fitted mean crossing error, "
            "not spatial prediction uncertainty. Bracketed analysis excludes crossings outside sampled elevations.",
            "Calibration pairs are in-state R0-qualified cells. Bias is SNODAS minus R0. "
            "Regression predicts SNODAS floor from R0 floor.",
            "Operating base below floor minus SE counts as false negative. Negative base above floor "
            "counts as false positive. Missing fits excluded. R2_holdout excludes all negative stations.",
            "Vertical uses published control or Bitterroot endpoints, sampled range for sweep cells, "
            "or local 10 m 3DEP reprojection for #226 private groups. Point controls have no vertical. "
            "Shadow tiers replay shared gates on the same local grid for every rung, holding #226 road, return, steepness and transport fixed.",
            "Local route sensitivity recomputes return, steepness and transport on the parcel-centred grid. "
            "Raw positive-slope crossings can diverge on almost flat fits. Use bracketed calibration for interpretation.",
            "SNODAS assimilates observations and may share inputs with station fits. "
            "R0 counts July to June. December to March truncates shoulder snow. "
            "The base test differs from #235's skiable vertical test. No R0 policy change.",
        ],
        **summarize(rows),
        rows=rows,
    )
    packet = stamped(OUT.relative_to(ROOT).as_posix(), data)
    OUT.write_text(json.dumps(packet, allow_nan=False, separators=(",", ":")) + "\n")


def main():
    sn.CACHE.mkdir(exist_ok=True, parents=True)
    before, _ = sn.guard()
    sn.collect()
    prepare()
    parcels()
    stations()
    snow = sn.counts()
    rows = [compare(s, snow) for s in sites()]
    after, used = sn.guard()
    # Cache grows monotonically. Each pending entry is renamed, never copied.
    disk = dict(
        free_before=before,
        free_after=after,
        cache_bytes=used,
        peak_scratch_bytes=used,
        guard_bytes=5 * 2**30,
        scratch_cap_bytes=500_000_000,
    )
    publish(rows, disk, CONTROL_SHA)


if __name__ == "__main__":
    main()
