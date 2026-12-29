"""Run python scripts/snowrecon_wa_west.py from the repository root.

Use an empty ~/.cache/snowrecon/us/wa-west for new source snapshots. Each
parcel request has a bounded envelope and a closed list of public attributes.
Keep full cadastral responses and intermediate UTM geometries outside docs.
The southern Clackamas window moves west of Hood River. Its original 45.20,
-121.60 reference point is used for a snow comparison only.
"""

import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import requests
import snowrecon_south_cascades as south
import snowrecon_us_gates as us
from pyogrio.raw import read
from snowrecon_central_cascades import distinct_pass_sites, grid
from snowrecon_inputs import stamped
from snowrecon_south_cascades import UTM, box, br, fiona, rasterio, sh, shape, west

OUT = Path("docs/snowrecon_us/wa-west")
CACHE = Path.home() / ".cache/snowrecon/us/wa-west"
CENTERS = {
    "st-helens-w": (46.16, -122.40),
    "st-helens-e": (46.16, -122.00),
    "lewis-river": (45.98, -122.20),
    "mineral": (46.70, -122.10),
    "snoqualmie-w": (47.44, -121.60),
    "stevens-pass-w": (47.76, -121.60),
    "hood-west": (45.52, -122.00),
    "hood-south": (45.20, -121.92),
}


def bounds(name):
    y, x = CENTERS[name]
    return [
        round(x - 0.1, 3),
        round(y - 0.08, 3),
        -121.93 if name == "st-helens-e" else round(x + 0.1, 3),
        round(y + 0.08, 3),
    ]


def fits():
    out = {}
    for name, center in CENTERS.items():
        fit = us.floor(*center)
        out[name] = dict(
            center=center,
            bounds=bounds(name),
            **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m")},
        )
    comparison = us.floor(45.20, -121.60)
    out["hood-south"]["reference_only"] = dict(
        center=[45.20, -121.60],
        **{k: comparison[k] for k in ("n", "r2", "floor_m", "se_m")},
    )
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "fits.json").write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    return out


PAD = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__"
ARCHIVES = {
    "WA": "78%2F8c%2F93%2F788c939ba1250ac2dd74946addb2d4b5c16c1abf",
    "OR": "92%2F7a%2F66%2F927a66aabe81df51f6cc47ab17ef8ad0d24323b8",
}
OR_URL = "https://services3.arcgis.com/I2eWXOndpF9m8oKC/arcgis/rest/services/Taxlots/FeatureServer/0"
FIELDS = "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"
COUNTIES = {
    "15": "Cowlitz",
    "41": "Lewis",
    "11": "Clark",
    "33": "King",
    "61": "Snohomish",
    "59": "Skamania",
    "53": "Pierce",
}


def setup():
    CACHE.mkdir(exist_ok=True, parents=True)
    br.CACHE = south.CACHE = CACHE
    south.WINDOWS = {n: bounds(n) for n in CENTERS}
    south.FIPS = {"Clackamas": "41005", **{v: "530" + k for k, v in COUNTIES.items()}}


def fetch_pad(state):
    return br.fetch(state + ".zip", PAD + ARCHIVES[state])


def params(name):
    return {
        "geometry": ",".join(map(str, bounds(name))),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "where": "1=1",
        "spatialRel": "esriSpatialRelIntersects",
    }


def page_params(name):
    return dict(
        **params(name),
        outFields="OBJECTID,TLNO" if name.startswith("hood-") else FIELDS,
        outSR=4326,
        returnGeometry="true",
        f="geojson",
        orderByFields="OBJECTID",
    )


def lots(name):
    path = CACHE / (name + ".lots")
    if path.exists():
        data = json.loads(path.read_bytes())
        expected = set(page_params(name)["outFields"].split(","))
        if any(set(row["properties"]) != expected for row in data):
            raise ValueError("Unexpected cached attributes")
        return data
    url = OR_URL if name.startswith("hood-") else south.WA[0]

    def get(**p):
        r = requests.get(url + "/query", params=p, timeout=150)
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            raise ValueError(data["error"]["code"])
        return data

    count = get(f="json", returnCountOnly="true", **params(name))["count"]
    print(name, count, flush=True)
    rows = []
    fields = page_params(name)["outFields"].split(",")
    while len(rows) < count:
        page = get(**page_params(name), resultOffset=len(rows), resultRecordCount=500)[
            "features"
        ]
        if not page or any(set(r["properties"]) != set(fields) for r in page):
            raise ValueError(name)
        rows.extend(page)
    if len(rows) != count or len({r["properties"]["OBJECTID"] for r in rows}) != count:
        raise ValueError(name)
    path.write_text(json.dumps(rows))
    print(name, "done", len(rows), flush=True)
    return rows


@lru_cache(None)
def pad(state, layer="Fee"):
    path = f"/vsizip/{fetch_pad(state)}/PADUS4_0_State{state}.gdb"
    fields = ["Own_Type", "Own_Name"] if layer == "Fee" else ["Unit_Nm"]
    zone = box(-122.65, 45, -121.3, 48)
    meta, _, wkbs, cols = read(
        path,
        layer=f"PADUS4_0{layer}_State_{state}",
        columns=fields,
        bbox=west.to_metres(zone, "ESRI:102039").bounds,
    )
    labels = []
    geoms = []
    projected_zone = west.to_metres(zone, "ESRI:102039")
    for wkb, values in zip(wkbs, zip(*cols)):
        d = dict(zip(meta["fields"], values))
        if layer == "Fee":
            if d["Own_Type"] == "PVT":
                continue
        elif d["Unit_Nm"] != "Mount St. Helens National Volcanic Monument":
            continue
        g = sh.from_wkb(wkb)
        if not g.envelope.intersects(projected_zone):
            continue
        geoms.append(g)
        labels.append(d.get("Own_Name"))
    if not geoms:
        raise ValueError(state)
    return sh.STRtree(west.to_metres(geoms, UTM, source=meta["crs"])), labels


@lru_cache(None)
def tribes():
    path = br.fetch(
        "ai.zip",
        "https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/tl_2025_us_aiannh.zip",
    )
    with fiona.open("zip://" + str(path)) as src:
        areas = [
            shape(f.geometry).buffer(0) for f in src.filter(bbox=(-123, 45, -121, 48))
        ]
    if not areas:
        raise ValueError("missing tribal land")
    return sh.STRtree(areas)


def identity(name, feature):
    p = feature["properties"]
    if name.startswith("hood-"):
        return "Clackamas", str(p["TLNO"] or "").strip()
    return COUNTIES.get(p["COUNTY_NM"]), str(p["ORIG_PARCEL_ID"] or "").strip()


def inventory(name, ds, c):
    data = lots(name)
    zone = box(*bounds(name))
    tree, labels = pad("OR" if name.startswith("hood-") else "WA")
    area = box(*ds.bounds).buffer(5000)
    indices = tree.query(area)
    clipped = sh.clip_by_rect(tree.geometries[indices], *area.bounds)
    local = sh.make_valid(clipped)
    labels = [labels[i] for i in indices]
    tree = sh.STRtree(local)
    sh.prepare(local)
    ids = Counter(identity(name, r) for r in data)
    c["records"] = len(data)
    groups = {}
    for r in data:
        if not r["geometry"]:
            continue
        poly = shape(r["geometry"])
        if not zone.covers(poly.centroid):
            continue
        county, pid = identity(name, r)
        g = west.to_metres(poly, UTM).buffer(0)
        if not county or g.geom_type != "Polygon" or g.area < 40 * west.ACRE:
            continue
        c["screened"] += 1
        if (
            ids[county, pid] != 1
            or not re.fullmatch(r"[A-Z0-9 .-]{3,40}", pid)
            or not re.search(r"\d{3}", pid)
        ):
            c["invalid_id"] += 1
            continue
        if len(tribes().query(poly, predicate="intersects")):
            c["tribal"] += 1
            continue
        near = tree.query(g, predicate="intersects")
        if any(not tree.geometries[i].touches(g) for i in near):
            c["public"] += 1
            continue
        c["private"] += 1
        if not box(*ds.bounds).covers(g.buffer(60)):
            c["outside_dem"] += 1
            continue
        groups.setdefault(county, {})[pid] = g
    return groups, tree, labels


def screen(name):
    c = Counter()
    out = []
    with rasterio.open(south.mosaic(name)) as ds:
        groups, tree, labels = inventory(name, ds, c)
        print(name, c, flush=True)
        for county, lots_by_id in groups.items():
            for ids, g in br.candidates(lots_by_id):
                pair = len(ids) > 1
                c["assemblies" if pair else "singles"] += 1
                z, mask, _ = grid(ds, g)
                low, high = float(z[mask].min()), float(z[mask].max())
                if high - low < us.screening_relief_m():
                    c["relief"] += 1
                    continue
                pt = west.from_metres(g.centroid, UTM)
                fit = us.floor(pt.y, pt.x)
                if fit["floor_m"] is not None:
                    if high - max(low, fit["floor_m"]) < us.screening_relief_m():
                        c["floor"] += 1
                        continue
                    supported = high - max(low, fit["floor_m"])
                    c[
                        "above_floor"
                        if supported >= us.CFG["minimum_vertical_m"]
                        else "within_margin"
                    ] += 1
                else:
                    c["unknown_floor"] += 1
                near = tree.query(g, predicate="dwithin", distance=50)
                out.append(
                    {
                        "county": county,
                        "parcel": " + ".join(ids),
                        "lat": pt.y,
                        "lon": pt.x,
                        "low": low,
                        "high": high,
                        "drop": high - low,
                        "m2": g.area,
                        "public_adjacent": bool(len(near)),
                        "usfs_adjacent": any(labels[i] == "USFS" for i in near),
                        "blm_adjacent": any(labels[i] == "BLM" for i in near),
                        "geometry": json.loads(sh.to_geojson(g)),
                    }
                )
    print(name, c, len(out), flush=True)
    (CACHE / (name + ".queue")).write_text(json.dumps({"counts": c, "rows": out}))


def roads(name):
    zone = box(*bounds(name)).buffer(0.07)
    counties = {identity(name, r)[0] for r in lots(name)} - {None}
    segments = []
    for county in sorted(counties):
        file = "tl_2025_" + south.FIPS[county] + "_roads.zip"
        path = br.fetch(file, br.ROADS.rsplit("/", 1)[0] + "/" + file)
        with fiona.open("zip://" + str(path)) as src:
            segments.extend(
                shape(f.geometry)
                for f in src.filter(bbox=zone.bounds)
                if f.properties["MTFCC"] in {"S1100", "S1200", "S1400"}
            )
    if not segments:
        raise ValueError(name)
    return sh.STRtree(west.to_metres(segments, UTM))


def route(job):
    name, v = job
    g = shape(v.pop("geometry"))
    with rasterio.open(CACHE / (name + ".tif")) as ds:
        t = west.terrain(ds, g, v["lat"], v["lon"])
    a = t["calibration"]
    result = us.evaluate(
        dict(
            **a,
            drop=v["drop"],
            road_m=v["road_m"],
            steep_sustained=t["steep_sustained"],
            return_15_25_m=t["return_15_25_m"],
            transport=t["cat"]["feasible"],
        )
    )
    if result["tier"] == "fail":
        return {"tier": "fail", "binding_gate": result["binding_gate"]}
    v.update(
        {
            k: t[k]
            for k in (
                "return_15_25_m",
                "steep_max_run_m",
                "steep_sustained",
                "cat",
                "tracked",
                "lift",
            )
        }
    )
    v.update(
        tier=result["tier"],
        binding_gate=result["binding_gate"],
        passed=result["tier"] == "pass",
        gates={k: b["pass"] for k, b in result["gates"].items()},
        shortfall_m=-result["shortfall"]["margin"] if "shortfall" in result else None,
        floor_m=a["floor_m"],
        se_m=a["se_m"],
        floor_stations=a["n"],
        floor_r2=a["r2"],
        vert_above_snowline_m=a["vert_above_floor_m"],
        ski_ac_above_floor=a["ski_ac_above_floor"],
        capacity_days=a["models"][us.CFG["active"]]["days_without_refill"],
        pilot_capacity_days=a["gross_models"]["commercial_cat"]["days_without_refill"],
        geometry=south.geo(g),
    )
    return v


def routes(name, pool):
    data = json.loads((CACHE / (name + ".queue")).read_bytes())
    tree = roads(name) if data["rows"] else None
    c = Counter(data["counts"])
    jobs = []
    for v in data["rows"]:
        v["road_m"] = br.distance(tree, shape(v["geometry"]))
        if v["road_m"] > us.CFG["road_limit_m"]:
            c["road"] += 1
            continue
        jobs.append((name, v))
    c["routed"] = len(jobs)
    print(name, len(jobs), "routing", flush=True)
    rows = list(pool.map(route, jobs))
    print(name, Counter(v["tier"] for v in rows), flush=True)
    (CACHE / (name + ".results")).write_text(
        json.dumps({"counts": c, "rows": rows}, allow_nan=False)
    )


def card(name, v, monument):
    g = south.projected(v)
    pt = west.from_metres(g.centroid, UTM)
    ordered = sorted(
        us.inventory(), key=lambda s: us.sl.distance((pt.y, pt.x), us.inventory()[s][2])
    )
    station = next(s for s in ordered if us.annual(s))
    weather = us.storm(station)
    pid = (
        "WW-"
        + south.FIPS[v["county"]]
        + "-"
        + v["parcel"].replace(" + ", "-").replace(" ", "")
    )
    v.update(
        snowrecon_id=pid,
        area=name + " · " + v["county"],
        deck="wa-west",
        score=None,
        m2=round(g.area),
        lat=round(pt.y, 6),
        lon=round(pt.x, 6),
        station=weather["ghcn_id"],
        station_km=us.sl.distance((pt.y, pt.x), us.inventory()[station][2]),
        pilot_storm_days=weather["snwd"]["interval"],
        winter_access="unknown",
        shortfall_gate=next(
            (
                k
                for k, passed in v["gates"].items()
                if passed is False and v["shortfall_m"] is not None
            ),
            None,
        ),
        monument_boundary_m=round(monument.boundary.distance(g)),
        monument_intersects=bool(monument.intersects(g)),
    )
    return v


def publish():
    rows = []
    report = {}
    monument = sh.union_all(sh.make_valid(pad("WA", "Designation")[0].geometries))
    south.OUT = OUT
    (OUT / "neighbors").mkdir(exist_ok=True)
    for name in CENTERS:
        data = json.loads((CACHE / (name + ".results")).read_bytes())
        counts = Counter(data["counts"])
        bindings = Counter({key: counts[key] for key in ("relief", "floor", "road")})
        tiers = Counter(
            dict.fromkeys(["pass", "discretion", "near", "unverified", "fail"], 0)
        )
        tiers["fail"] = sum(bindings.values())
        selected = []
        for v in data["rows"]:
            tiers[v["tier"]] += 1
            if v["binding_gate"]:
                bindings[v["binding_gate"]] += 1
            if v["tier"] != "fail":
                selected.append(card(name, v, monument))
        # Reuse the clipped edge writer with each window's full parcel response.
        south.publish_neighbors([{**v, "county": name} for v in selected])
        rows.extend(selected)
        stats = {
            k: counts[k]
            for k in [
                "records",
                "screened",
                "invalid_id",
                "private",
                "tribal",
                "public",
                "outside_dem",
                "singles",
                "assemblies",
                "above_floor",
                "within_margin",
                "unknown_floor",
                "routed",
            ]
        }
        report[name] = dict(
            **stats,
            tiers=tiers,
            binding_gates=bindings,
            passes=tiers["pass"],
            distinct_pass_sites=distinct_pass_sites(selected),
            published=len(selected),
        )
    rows.sort(
        key=lambda v: (
            ["pass", "discretion", "near", "unverified"].index(v["tier"]),
            v["shortfall_m"] is not None,
            -v["return_15_25_m"],
            v["snowrecon_id"],
        )
    )
    for i, v in enumerate(rows, 1):
        v["deck_rank"] = i
    for file in (OUT / "neighbors").glob("*.json"):
        if file.stem not in {v["snowrecon_id"] for v in rows}:
            file.unlink()
    totals = {
        "passes": sum(v["passed"] for v in rows),
        "distinct_pass_sites": distinct_pass_sites(rows),
    }
    (OUT / "report.json").write_text(
        json.dumps(dict(windows=report, **totals), indent=2) + "\n"
    )
    product = (OUT / "index.json").as_posix()
    result = stamped(
        product,
        dict(rows=rows, screened={n: {n: c} for n, c in report.items()}, **totals),
    )
    (OUT / "index.json").write_text(
        json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    setup()
    fits()
    with ProcessPoolExecutor(4) as pool:
        for name in CENTERS:
            screen(name)
            routes(name, pool)
    publish()
