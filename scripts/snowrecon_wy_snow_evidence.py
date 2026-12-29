"""Reproduce #278 examples and compare GHCN-Daily depth without changing live gates."""

import hashlib
import shutil
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean, median

import numpy as np
import shapely as sh
import snowrecon_r2_lever as w
from shapely.ops import transform
from snowrecon_inputs import stamped
from snowrecon_public_contact import public_contact

D = Path("/tmp/wy207C")
sl = w.us.sl
OUT = "data/snowrecon_us_wy_snow_evidence.json"
SHARD = "docs/snowrecon_us/wyoming/snow-evidence.json"
PBF = Path.home() / ".cache/snowrecon/us-controls/wyoming.pbf"
NETWORKS = {"USS": "SNTL", "USC": "COOP", "US1": "CoCoRaHS", "USW": "WBAN"}
NOAA = "https://noaa-ghcn-pds.s3.amazonaws.com/"
DAILY = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/"
YEARS = range(sl.END - sl.SEASONS + 1, sl.END + 1)


def guard(extra=0):
    D.mkdir(exist_ok=True)
    free = shutil.disk_usage(D).free
    used = sum(p.stat().st_size for p in D.iterdir())
    if free - extra <= 4 * 2**30 or used + extra > 250_000_000:
        raise RuntimeError("disk guard")
    return free, used


def ghcn_path(key):
    guard(10_000_000)
    path = sl.CACHE / key
    if path.exists():
        return path
    path = D / key
    if not path.exists():
        url = {
            "stations": NOAA + "ghcnd-stations.txt",
            "ghcnd-inventory.txt": NOAA + "ghcnd-inventory.txt",
        }.get(key, DAILY + key + ".dly")
        guard(45_000_000)
        raw = subprocess.check_output(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "60", url]
        )
        if not raw:
            raise ValueError(key)
        path.write_bytes(raw)
    return path


def catalog(points):
    periods = {}
    for x in ghcn_path("ghcnd-inventory.txt").read_text().splitlines():
        if x[31:35] == "SNWD":
            pos = float(x[12:20]), float(x[21:30])
            if any(
                abs(pos[0] - p[0]) < 1 and sl.distance(pos, p) <= 60 for p in points
            ):
                periods[x[:11]] = [int(x[36:40]), int(x[41:45])]
    result = {}
    for x in ghcn_path("stations").read_text().splitlines():
        k = x[:11]
        if k in periods:
            z = float(x[31:37])
            result[k] = {
                "id": k,
                "network": NETWORKS[k[:3]],
                "lat": float(x[12:20]),
                "lon": float(x[21:30]),
                "elev_m": z if z > -999 else None,
                "period": periods[k],
            }
    if result.keys() != periods.keys():
        raise ValueError("incomplete NOAA metadata")
    return result


def stats(seasons, years):
    return {
        "years": years,
        "complete_seasons": len(years),
        "snow_days": mean(sum(v >= 50 for v in seasons[y]) for y in years)
        if years
        else None,
        "median_max_cm": median(max(seasons[y]) for y in years) if years else None,
    }


def station(s):
    k = s["id"]
    seasons = defaultdict(list)
    metric = None
    digest = None
    if s["period"][1] >= YEARS.start - 1:
        path = ghcn_path(k)
        data = path.read_text()
        if not data.startswith(k) or not any(
            x[17:21] == "SNWD" for x in data.splitlines()
        ):
            raise ValueError(k)
        digest = w.us.file_digest(path)
        # Inject a local reader so the parser cannot call another weather service.
        item = w.gaps.adapt(sl.ghcn, fetch=lambda *_: data)((k, s["elev_m"]))
        for day, cm in item[2].items():
            seasons[day.year + (day.month >= 7)].append(cm)
        if s["elev_m"] is not None and k.startswith(("USS", "USC")):
            metric = sl.metric(item)
    years = [
        y for y in YEARS if len(seasons[y]) == (date(y, 7, 1) - date(y - 1, 7, 1)).days
    ]
    return dict(s, **stats(seasons, years), fit_sample=metric, daily_sha256=digest)


def fit(sample):
    f = sl.fit(sample)
    failures = []
    if f["n"] < 6:
        failures.append("fewer than 6 stations")
    if (f["r2"] or 0) < 0.4:
        failures.append("r² below 0.4 or unavailable")
    if (f["slope"] or 0) <= 0:
        failures.append("no positive slope")
    assert bool(failures) != sl.qualifies(f)
    return {
        "ids": [s["id"] for s in sample],
        "n": f["n"],
        "r2": f["r2"],
        "failures": failures,
    }


def evidence(site, stations):
    inventory = []
    nearby = []
    for s in stations.values():
        distance = sl.distance((site["lat"], site["lon"]), (s["lat"], s["lon"]))
        if distance > 60:
            continue
        inventory.append({"id": s["id"], "distance_km": distance})
        z = s["elev_m"]
        if (
            distance <= 25
            and z is not None
            and site["base_m"] - 300 <= z <= site["top_m"] + 300
        ):
            days = s["snow_days"]
            nearby.append(
                dict(
                    inventory[-1],
                    network=s["network"],
                    elev_m=z,
                    snow_days=days,
                    fit_snow_days=s["fit_sample"]["snow_days"]
                    if s["fit_sample"]
                    else None,
                    fit_max_cm=s["fit_sample"]["max_cm"] if s["fit_sample"] else None,
                    complete_seasons=s["complete_seasons"],
                    median_max_cm=s["median_max_cm"],
                    vs_target_days=None if days is None else days - w.us.D_STAR,
                )
            )
    for rows in (inventory, nearby):
        rows.sort(key=lambda r: r["distance_km"])
    samples = [
        stations[x["id"]]["fit_sample"]
        for x in inventory
        if stations[x["id"]]["fit_sample"]
    ]
    return {
        "inventory": inventory,
        "nearby": nearby,
        "R0": fit([s for s in samples if s["id"].startswith("USS")]),
        "R2": fit(samples),
    }


def terrain(ds, p):
    grid_window = w.geometry_window(ds, [p], pad_x=4, pad_y=4)
    grid = ds.window_transform(grid_window)
    z = ds.read(1, window=grid_window)
    m = w.geometry_mask([p], z.shape, grid, invert=True)
    if not m.any() or not np.isfinite(z[m]).all():
        raise ValueError("incomplete terrain")
    lon, lat = w.mt.inverse(p.centroid.x, p.centroid.y)
    return (
        {
            "lon": lon,
            "lat": lat,
            "base_m": float(z[m].min()),
            "top_m": float(z[m].max()),
        },
        z,
        m,
        grid,
    )


def controls(ds, sites):
    import osmium

    ways = (
        osmium.FileProcessor(str(PBF))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(("landuse", "winter_sports")))
    )
    result = []
    for way in ways:
        if not way.is_closed():
            continue
        poly = sh.Polygon([(n.lon, n.lat) for n in way.nodes])
        p = transform(w.mt.project, poly)
        matches = []
        for site in sites:
            dist = p.distance(sh.Point(*w.mt.project(site["lon"], site["lat"]))) / 1000
            if dist <= 60:
                matches.append({"ids": site["ids"], "distance_km": dist})
        if matches:
            if not p.is_valid:
                raise ValueError(way.id)
            result.append(
                dict(
                    terrain(ds, p)[0],
                    way_id=way.id,
                    version=way.version,
                    polygon_sha256=hashlib.sha256(poly.wkb).hexdigest(),
                    sites=matches,
                )
            )
    return result


def lots():
    guard()
    ids = sorted(
        {k for r in w.load(w.OUT)["site_examples"] for k in r["example"]["ids"]}
    )
    path = D / "features.json"
    if not path.exists():
        d = w.wy.query(
            w.wy.WY,
            {
                "where": "parcelnb IN (" + ",".join(repr(k) for k in ids) + ")",
                "outSR": 4326,
                "f": "geojson",
                "outFields": ",".join(w.FIELDS),
                "geometryPrecision": 8,
                "returnGeometry": "true",
            },
        )
        features = {w.attrs(f)["parcelnb"]: f["geometry"] for f in d["features"]}
        assert sorted(features) == ids and len(features) == len(d["features"])
        w.save(path, features)
    return {k: w.swan.project(v) for k, v in w.load(path).items()}


def prepare():
    keys = ["n43w107", "n44w110"]
    sources = w.load(w.OUT)["sources"]

    def fetch(url, path):
        w.gaps.adapt(w.fetch, guard=guard)(url, path)
        assert (
            w.us.file_digest(path) == sources["tiles"][url.split("_")[-1].split(".")[0]]
        )

    from types import SimpleNamespace

    # Reuse the original grid alignment and only populate tiles containing these sites.
    def selected(bounds):
        return set(w.mt.tiles(bounds)).intersection(keys)

    w.WORK = D
    w.gaps.adapt(
        w.prepare, mt=SimpleNamespace(tiles=selected), guard=guard, fetch=fetch
    )()
    if w.load(D / "dem.json") != {k: sources["tiles"][k] for k in keys}:
        raise ValueError("unexpected 3DEP tiles")


def build():
    before, _ = guard()
    parts = lots()
    prepare()
    public, _, tribes = w.gaps.context("WY")
    sites = []
    cards = []
    for ds in w.vrt():
        for example in w.load(w.OUT)["site_examples"]:
            r = example["example"]
            ids = r["ids"]
            p = sh.union_all([parts[k] for k in ids])
            if len(tribes.query(p, predicate="intersects")) or any(
                not p.touches(public.geometries[i])
                for i in public.query(p, predicate="intersects")
            ):
                raise ValueError("public or tribal overlap")
            a, z, m, grid = terrain(ds, p)
            if any(r[k] != v for k, v in w.route(ds, p, r["road_m"]).items()):
                raise ValueError("terrain drift")
            trace = {}
            ret = w.ak.segment_return(z, m, w.STEP, local=p, dst=grid, evidence=trace)
            if ret != r["return_m"]:
                raise ValueError("return drift")
            path = [
                w.mt.inverse(*(grid * (x + 0.5, y + 0.5))) for y, x in trace["path"]
            ]
            steep = w.ak.diagnose(z, m, w.STEP, "3DEP")[0]
            sites.append(
                dict(
                    r,
                    **a,
                    layouts=example["rows"],
                    floor_needed_m=a["top_m"] - w.us.CFG["minimum_vertical_m"],
                    steep_max_run_m=steep["steep_max_run_m"],
                    return_polyline=path,
                    public_contact_m=public_contact(p, public, 10),
                    ownership_class="private screen proxy",
                    acres=p.area / w.us.ACRE,
                )
            )
            cards.append(
                {
                    "snowrecon_id": "WY-SNOW-" + "-".join(ids),
                    "parcel": " + ".join(ids),
                    "area": ", ".join(r["counties"]) + ", WY",
                    "lat": a["lat"],
                    "lon": a["lon"],
                    "m2": p.area,
                    "drop": r["drop_m"],
                    "return_m": ret,
                    "road_m": r["road_m"],
                    "floor_m": None,
                    "capacity": None,
                    "geometry": transform(w.mt.inverse, p).__geo_interface__,
                    "parcels": [
                        transform(w.mt.inverse, parts[k]).__geo_interface__ for k in ids
                    ],
                }
            )
        areas = controls(ds, sites)
    points = [(s["lat"], s["lon"]) for s in sites + areas]
    stations = {k: station(s) for k, s in catalog(points).items()}
    for s in sites + areas:
        s.update(evidence(s, stations))
    for c, s in zip(cards, sites):
        s["controls"] = [
            a["way_id"] for a in areas if any(m["ids"] == s["ids"] for m in a["sites"])
        ] or "no_control"
        c["wy_snow"] = {
            "n0": s["R0"]["n"],
            "n2": s["R2"]["n"],
            "nearest": next(
                (
                    n
                    for n in s["nearby"]
                    if n["network"] in ("SNTL", "COOP") and n["snow_days"] is not None
                ),
                None,
            ),
            "nearest_fit": next(
                (n for n in s["nearby"] if n["fit_snow_days"] is not None), None
            ),
            "floor_needed_m": s["floor_needed_m"],
            "controls": s["controls"],
        }
        if not s["R0"]["failures"] or not s["R2"]["failures"]:
            raise ValueError("review new station fit")
    after, used = guard()
    doc = {
        "diagnostic": True,
        "source": "GHCN-Daily",
        "target_days": w.us.D_STAR,
        "method": {
            "snow_days": "Mean days with at least 50 cm SNWD in fully observed July–June seasons in the fixed window. No seasons gives null.",
            "fit_sample": "Shared snowline.metric uses the latest ten complete winters with data in the end year. R0 uses GHCN USS positions only. R2 adds USC. US1 and USW are inventory only.",
            "nearby": "Within 25 km of centroid and within 300 m of the base-to-top elevation interval.",
            "floor_needed_m": "3DEP top minus the shared minimum vertical. This upper bound says nothing about capacity.",
            "ownership_class": "Wyoming parcel screen outside tribal polygons and non-private PAD-US fee interiors. No title determination.",
            "controls": "OSM closed landuse=winter_sports ways within 60 km of the site centroid, measured to the polygon. No operating status inferred.",
            "return_polyline": "WGS84 lon/lat centres along 30 m chords of the 15–25 degree return, #278 grid and snowrecon_terrain.segment_return.",
        },
        "window": list(YEARS),
        "stations": stations,
        "sites": sites,
        "controls": areas,
        "provenance": {
            "terrain": "data/snowrecon_us_wy_terrain_first.json",
            "terrain_sha256": w.us.file_digest(w.OUT),
            "tiles": w.load(D / "dem.json"),
            "parcel_fields": w.FIELDS,
            "area_crs": w.mt.CRS,
            "cell_m": w.STEP,
            "contact_buffer_m": 10,
            "pad_sha256": w.wy.WY.digest,
            "osm": "Geofabrik Wyoming, OpenStreetMap contributors, ODbL",
            "pbf_sha256": w.us.file_digest(PBF),
            "inventory": NOAA + "ghcnd-inventory.txt",
            "metadata": NOAA + "ghcnd-stations.txt",
            "daily": DAILY,
            "catalog_sha256": {
                k: w.us.file_digest(ghcn_path(k))
                for k in ["stations", "ghcnd-inventory.txt"]
            },
        },
        "disk_bytes": {"before": before, "after": after, "scratch": used},
    }
    w.save(w.ROOT / OUT, stamped(OUT, doc))
    w.save(w.ROOT / SHARD, stamped(SHARD, {"rows": cards}))


if __name__ == "__main__":
    build()
