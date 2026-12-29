"""AK-0b: test AWDB equivalence before attempting any gap fill.

Build alongside AK-0 (#265). The published comparisons and options replay offline.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from collections import defaultdict
from pathlib import Path
import argparse
from unittest.mock import patch
from urllib.parse import urlencode
import hashlib
import json
import shutil
import subprocess

import numpy as np

if __package__:
    from . import snowrecon_us_gates as us
else:
    import snowrecon_us_gates as us

sl = us.sl
ROOT = us.ROOT
CACHE = ROOT / ".west/ak0b"
OUT = ROOT / "data/snowrecon_us_ak_snowfit_2.json"
COAST = "https://www2.census.gov/geo/tiger/TIGER2025/COASTLINE/tl_2025_us_coastline.zip"
DIVIDE = (
    "https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer/3/query?"
    + urlencode(
        dict(
            f="geojson",
            where="huc6='190202'",
            outFields="name,huc6",
            outSR=4326,
            geometryPrecision=5,
            maxAllowableOffset=0.0001,
        )
    )
)
YEARS = range(sl.END - sl.SEASONS + 1, sl.END + 1)


def guard():
    CACHE.mkdir(exist_ok=True, parents=True)
    if (
        shutil.disk_usage(CACHE).free < 5 * 2**30
        or sum(p.stat().st_size for p in CACHE.iterdir()) > 300_000_000
    ):
        raise RuntimeError("AK-0b disk guard")


def fetch(name, url):
    guard()
    dest = CACHE / name
    if not dest.exists():
        raw = subprocess.check_output(
            [
                "curl",
                "-fsSL",
                "--connect-timeout",
                "10",
                "--max-time",
                "65",
                "--max-filesize",
                "50000000",
                url,
            ],
            stderr=subprocess.PIPE,
        )
        if name.endswith(".json"):
            json.loads(raw)
        dest.write_bytes(raw)
    return dest


def seasons(daily):
    years = defaultdict(list)
    for day, cm in daily.items():
        y = day.year + (day.month >= 7)
        if y <= sl.END:
            years[y].append(cm)
    return {
        y: sum(v >= 50 for v in values)
        for y, values in years.items()
        if len(values) == (date(y, 7, 1) - date(y - 1, 7, 1)).days
    }


def awdb(r):
    key = r["id"]
    name = f"{sl.END}-" + key.replace(":", "_") + ".json"
    try:
        fetch(
            name,
            sl.AWDB
            + f"data?stationTriplets={key}&elements=SNWD&duration=DAILY&beginDate=POR&endDate={sl.END}-06-30",
        )
        # snwd() uses the cached JSON and applies its normal inch conversion.
        return sl.snwd((key, r["elev_m"], sl.AWDB)), None
    except subprocess.CalledProcessError as exc:
        return None, f"curl_{exc.returncode}"
    except (ValueError, KeyError):
        return None, "invalid_response"


def collect(rows):
    with patch.object(sl, "CACHE", CACHE), ThreadPoolExecutor(4) as pool:
        return dict(zip([r["id"] for r in rows], pool.map(awdb, rows)))


def comparison(key, ghcn, other, error):
    g = seasons(ghcn[2])
    a = seasons(other[2]) if other else {}
    gm, am = sl.metric(ghcn), sl.metric(other) if other else None
    window = sorted(
        set(YEARS) | set((gm or {}).get("years", [])) | set((am or {}).get("years", []))
    )
    rows = [
        dict(
            end=y,
            ghcn=g.get(y),
            awdb=a.get(y),
            abs_delta=abs(g[y] - a[y]) if y in a and y in g else None,
        )
        for y in window
    ]
    reasons = []
    if error:
        reasons.append(error)
    else:
        if bool(gm) != bool(am) or any((y in g) != (y in a) for y in window):
            reasons.append("different_complete_seasons")
        if any((v["abs_delta"] or 0) > 2 for v in rows):
            reasons.append("difference_over_two_days")
        if not any(v["abs_delta"] is not None for v in rows):
            reasons.append("no_joint_season")
    return dict(
        id=key, ghcn_id=ghcn[0], years=rows, reasons=reasons, agrees=not reasons
    )


def compare(stations, responses):
    result = []
    for r in stations:
        if not r["ghcn_id"]:
            continue
        key = r["ghcn_id"]
        raw = ROOT / ".west/ak0" / key
        with patch.object(sl, "CACHE", raw.parent if raw.exists() else sl.CACHE):
            ghcn = sl.ghcn((key, r["elev_m"]))
        if (sl.metric(ghcn) or {}).get("snow_days") != r["snow_days"] or sorted(
            set(seasons(ghcn[2])) & set(YEARS)
        ) != r["complete"]:
            raise ValueError(f"AK-0 GHCN drift: {key}")
        result.append(comparison(r["id"], ghcn, *responses[r["id"]]))
    return result


def fill(stations, checks):
    required = {r["id"] for r in stations if r["ghcn_id"]}
    accepted = (
        bool(required)
        and {c["id"] for c in checks} == required
        and all(c["agrees"] for c in checks)
    )
    gaps = [r for r in stations if not r["ghcn_id"]]
    extra = collect(gaps) if accepted else {}
    filled = []
    for r in stations:
        row = dict(r, source="ghcn" if r["ghcn_id"] else None)
        if r["id"] in extra:
            item, error = extra[r["id"]]
            if error:
                row["error"] = error
            else:
                metric = sl.metric(item)
                row.update(
                    source="awdb_substitute",
                    complete=sorted(set(seasons(item[2])) & set(YEARS)),
                )
                if metric:
                    row.update(metric, eligible=True)
        filled.append(row)
    return accepted, filled


def summary(ak, base, stations):
    """Replay the exact AK-0 centres and operating footprints without fetching terrain."""
    by_id = {r["id"]: r for r in base["stations"]}
    out = {}
    for region, old in base["regions"].items():
        cells = [ak.local(stations, c["lat"], c["lon"]) for c in old["cells"]]
        controls = {
            name: ak.operating(base["controls"][name], stations)
            for name in old["controls"]
        }
        negatives = {}
        for key in old["negatives"]:
            s = by_id[key]
            f = ak.local(stations, s["lat"], s["lon"])
            negatives[key] = dict(
                fit=f,
                above_floor=(
                    None if f["floor_m"] is None else s["elev_m"] >= f["floor_m"]
                ),
            )
        verdict = ak.verdict(cells, list(controls.values()), list(negatives.values()))
        out[region] = dict(
            **verdict,
            controls={
                n: dict(fit=r["fit"], floor_tier=r["floor_tier"])
                for n, r in controls.items()
            },
            negatives=negatives,
            qualified_cells=[
                i for i, f in enumerate(cells) if f["floor_m"] is not None
            ],
        )
        if any((k in old and v != old[k]) for k, v in verdict.items()) and not any(
            r.get("source") == "awdb_substitute" for r in stations
        ):
            raise ValueError(region)
    return out


def coordinates(r):
    return r["lat"], r["lon"]


def geography(points):
    import pyogrio
    import shapely as sh
    from pyproj import Transformer

    coast = fetch("coast.zip", COAST)
    divide = fetch("divide.json", DIVIDE)
    basin = sh.geometry.shape(
        json.loads(divide.read_bytes())["features"][0]["geometry"]
    )
    sh.prepare(basin)
    meta, _, geo, _ = pyogrio.raw.read(
        str(coast), bbox=(-170, 53, -129, 72), columns=[]
    )
    transform = Transformer.from_crs(meta["crs"], 3338, always_xy=True)
    lines = sh.transform(
        sh.from_wkb(geo), lambda xy: np.column_stack(transform.transform(*xy.T))
    )
    tree = sh.STRtree(lines)
    project = Transformer.from_crs(4326, 3338, always_xy=True)
    evidence = {}
    for key, p in points.items():
        lat, lon = coordinates(p)
        pt = sh.Point(*project.transform(lon, lat))
        evidence[key] = dict(
            coast_km=float(pt.distance(lines[tree.nearest(pt)]) / 1000),
            sound_side=bool(sh.contains_xy(basin, lon, lat)),
        )
    return evidence, {
        url: hashlib.sha256(path.read_bytes()).hexdigest()
        for url, path in [(COAST, coast), (DIVIDE, divide)]
    }


def coastal_fit(sample, coast_km):
    if len(sample) < 6:
        return None
    x = np.array([[1, r["elev_m"], r["coast_km"]] for r in sample])
    y = np.array([r["snow_days"] for r in sample])
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank < 3 or beta[1] <= 0 or not np.var(y):
        return None
    rss = float(np.sum((y - x @ beta) ** 2))
    r2 = 1 - rss / float(np.sum((y - y.mean()) ** 2))
    if r2 < 0.4:
        return None
    h = (us.D_STAR - beta[0] - beta[2] * coast_km) / beta[1]
    z = np.array([1, h, coast_km])
    se = np.sqrt(rss / (len(y) - 3) * (z @ np.linalg.inv(x.T @ x) @ z)) / beta[1]
    return dict(floor_m=float(h), se_m=float(se), r2=r2)


def elevation(p):
    url = "https://epqs.nationalmap.gov/v1/json?" + urlencode(
        dict(x=p["lon"], y=p["lat"], wkid=4326, units="Meters", includeDate="true")
    )
    v = json.loads(fetch(f'{p["x"]}_{p["y"]}.json', url).read_bytes())
    h = float(v["value"])
    if h < -999 or not np.isfinite(h):
        raise ValueError(url)
    return dict(url=url, elev_m=h, raster=v["rasterId"])


def shadow_point(option, p, sites, kind):
    dist = [(sl.distance(coordinates(p), coordinates(r)), r) for r in sites]
    if option == "proximity":
        nearby = [r for d, r in dist if d <= 10 and r["snow_days"] >= us.D_STAR]
        result = dict(stations=[r["id"] for r in nearby], supported=False)
        if not nearby:
            return result
        if kind == "cell":
            result.update(elevation(p))
            height = result["elev_m"]
        else:
            height = p["base_m"] if kind == "control" else p["elev_m"]
        result["supported"] = any(abs(height - r["elev_m"]) <= 150 for r in nearby)
        return result
    if option == "coastal":
        sample = [r for d, r in dist if d <= us.CFG["radius_km"]]
        fit = coastal_fit(sample, p["coast_km"])
    else:
        sample = [
            r
            for d, r in dist
            if d <= us.CFG["diagnostics"]["r1_radius_km"]
            and r["sound_side"] == p["sound_side"]
        ]
        fit = us.fitted(sample)
    result = dict(stations=[r["id"] for r in sample], supported=False)
    if not fit or fit["floor_m"] is None:
        return result
    h = fit["floor_m"]
    result.update({k: fit[k] for k in ("floor_m", "se_m", "r2")})
    if (
        h <= 0
        or all(r["snow_days"] > us.D_STAR for r in sample)
        or min(r["elev_m"] for r in sample) - h > 300
        or h - max(r["elev_m"] for r in sample) > 300
    ):
        return result
    result["supported"] = True
    if kind == "control":
        vert = max(0, p["top_m"] - max(p["base_m"], h))
        result["supported"] = (
            vert >= us.CFG["minimum_vertical_m"] - us.CFG["near_floor_se"] * fit["se_m"]
        )
    if kind == "negative":
        result["supported"] = p["elev_m"] < h
    return result


def appendix(base, stations):
    points = {s["id"]: s for s in stations if s["eligible"]}
    points.update(
        {k: r for k, r in base["controls"].items() if r["geometry"] != "no_geometry"}
    )
    negatives = {r["id"] for r in base["negatives"]}
    points.update({r["id"]: r for r in base["stations"] if r["id"] in negatives})
    for region, rows in base["regions"].items():
        points.update({f"{region}-{i}": r for i, r in enumerate(rows["cells"])})
    geo, sources = geography(points)
    points = {k: dict(v, **geo[k]) for k, v in points.items()}
    sites = [points[s["id"]] for s in stations if s["eligible"]]
    variants = {}
    for option in ("coastal", "proximity", "divide"):
        results = {}
        for region, rows in base["regions"].items():
            if option == "divide" and region not in ("Southcentral", "Chugach"):
                results[region] = dict(applicable=False)
                continue
            cells = {
                str(i): shadow_point(option, points[f"{region}-{i}"], sites, "cell")
                for i in range(len(rows["cells"]))
            }
            controls = {
                k: shadow_point(option, points[k], sites, "control")
                for k in rows["controls"]
                if k in points
            }
            comparisons = {
                k: shadow_point(option, points[k], sites, "negative")
                for k in rows["negatives"]
            }
            proxy = option == "proximity"
            results[region] = dict(
                applicable=True,
                cells_qualifying=sum(v["supported"] for v in cells.values()),
                controls_near_or_better=(
                    None if proxy else sum(v["supported"] for v in controls.values())
                ),
                negatives_below=(
                    None if proxy else sum(v["supported"] for v in comparisons.values())
                ),
                cells=cells,
                controls=controls,
                negatives=comparisons,
            )
            if proxy:
                results[region].update(
                    controls_supported=sum(v["supported"] for v in controls.values()),
                    negative_false_signals=sum(
                        v["supported"] for v in comparisons.values()
                    ),
                )
        variants[option] = results
    return dict(
        shadow_only=True,
        sources=sources,
        geography=geo,
        options=variants,
        method=dict(
            coastal="60 km OLS on elevation and EPSG:3338 distance to TIGER coastline. Six sites, full rank, positive elevation coefficient, R² >=0.4, mean crossing SE with n-3 residual df.",
            proximity="Within 10 km and ±150 m of an eligible SNTL meeting D*. Test grid centre elevations from EPQS, control bases and negative station elevations. No floor or near tier exists for this test. Report support and false signals separately.",
            divide="R1 radius and regression within the same side of the USGS WBD Prince William Sound drainage divide (HUC6 190202), a Chugach/Kenai crest proxy only in Southcentral and Chugach.",
            filters="Count usable crossings only, excluding saturation and extrapolation beyond 300 m. Floor controls use AK-0 vertical and one SE. Missing control geometry omitted.",
        ),
    )


def build(ak, raw, responses=None):
    base = json.loads(raw)
    stations = [r for r in base["stations"] if r["role"] == "SNTL"]
    joined = [r for r in stations if r["ghcn_id"]]
    if responses is None:
        responses = collect(joined)
    checks = compare(joined, responses)
    accepted, filled = fill(stations, checks)
    before = summary(ak, base, stations)
    after = summary(ak, base, filled)
    if not accepted and before != after:
        raise ValueError("AK-0 changed without equivalence")
    fields = [
        "id",
        "ghcn_id",
        "region",
        "source",
        "complete",
        "years",
        "snow_days",
        "max_cm",
        "eligible",
        "error",
    ]
    data = dict(
        diagnostic=True,
        baseline_sha256=hashlib.sha256(raw).hexdigest(),
        equivalence=dict(
            accepted=accepted,
            station_count=len(checks),
            method="Require identical complete seasons in 2017-2026 and all seasons used by either shared metric, at least one paired year per station, and absolute annual snow-day differences <=2. Missing observations are unknown.",
            endpoint=sl.AWDB
            + "data?stationTriplets={id}&elements=SNWD&duration=DAILY&beginDate=POR&endDate="
            + str(sl.END)
            + "-06-30",
            comparisons=checks,
        ),
        stations=[{k: r[k] for k in fields if k in r} for r in filled],
        missing={
            r["id"]: ("incomplete_series" if r["source"] else "no_unique_join")
            for r in filled
            if not r["eligible"]
        },
        before=before,
        after=after,
    )
    if any(v["verdict"] == "not_validated" for v in after.values()):
        data["appendix"] = appendix(base, filled)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline", type=Path, default=ROOT / "data/snowrecon_us_ak_snowfit.json"
    )
    args = parser.parse_args()
    import snowrecon_ak_snowfit as ak

    guard()
    raw = args.baseline.read_bytes()
    report = build(ak, raw)
    guard()
    OUT.write_text(
        json.dumps(report, allow_nan=False, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
