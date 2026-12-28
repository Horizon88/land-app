"""Central Cascades. Run with 'fits' before 'fetch', then 'screen' and 'publish'."""

import json
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

import requests
import snowrecon_us_gates as us
import snowrecon_warners as w
from snowrecon_warners import UTM, box, br, fiona, np, rasterio, sh, shape, west

CACHE = Path.home() / ".cache/snowrecon/us/central"
OUT = west.DOCS / "snowrecon_us/central-cascades"
CFG = us.CFG
WINDOWS = {
    "Lane": (-122.54, 43.59, -121.91, 44.24),
    "Klamath": (-121.91, 43.59, -121.63, 43.66),
    "Linn": (-122.54, 44.24, -121.91, 44.72),
    "Marion": (-122.54, 44.72, -121.91, 45.01),
    "Jefferson": (-121.91, 44.38, -121.29, 44.74),
    "Lane south": (-122.62, 43.38, -122.24, 43.59),
}
FIPS = {
    "Lane": "41039",
    "Klamath": "41035",
    "Linn": "41043",
    "Marion": "41047",
    "Jefferson": "41031",
    "Lane south": "41039",
}
SOURCES = {
    "Jefferson": (
        "https://services9.arcgis.com/dIA9AjOhvJOMDUJZ/arcgis/rest/services/Jefferson_County_Taxlots/FeatureServer/0",
        "MapTaxlot",
    ),
    "Lane": (
        "https://services3.arcgis.com/NbWCmkRTtvyr63CT/arcgis/rest/services/Taxlot__Public/FeatureServer/0",
        "maptaxlot",
    ),
    "Linn": (
        "https://services9.arcgis.com/PqtMqei1mqyJiBzd/arcgis/rest/services/taxlots/FeatureServer/0",
        "PIN",
    ),
    "Marion": (
        "https://services3.arcgis.com/SXXjryU22GsO8OEC/arcgis/rest/services/Parcels/FeatureServer/0",
        "TAXLOT",
    ),
    "Klamath": (w.SOURCES["Klamath"][0], "MAPTAXLOT_"),
}
EXTRA = {
    "Deschutes north": (-121.91, 44.38, -121.29, 44.74),
    "Lane west": (-122.93, 43.45, -122.62, 43.92),
    "Klamath crest": (-122.24, 43.59, -121.91, 43.66),
    "Lane divide": (-122.54, 44.24, -121.91, 44.38),
    "Linn crest": (-121.91, 44.38, -121.65, 44.72),
}
WINDOWS.update(EXTRA)
SOURCES["Deschutes"] = (w.SOURCES["Deschutes"][0], "TAXLOT")
FIPS.update(
    {k: "41017" if k.startswith("Deschutes") else FIPS[k.split()[0]] for k in EXTRA}
)


def source(c):
    return SOURCES[c.split()[0]]


def setup():
    CACHE.mkdir(exist_ok=True, parents=True)
    w.CACHE = br.CACHE = CACHE
    w.WINDOWS = WINDOWS
    w.FIPS = FIPS
    w.OUT = OUT


def params(c, pad):
    b = box(*WINDOWS[c])
    if pad:
        b = b.buffer(0.1)
    return {
        "geometry": ",".join(map(str, b.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "where": "1=1",
    }


def fetch(c, pad):
    path = CACHE / (c + (".pad" if pad else ".lots"))
    if path.exists():
        return json.loads(path.read_bytes())
    url, field = (west.PAD, "Own_Name,Own_Type") if pad else source(c)

    def get(endpoint="", **kwargs):
        response = requests.get(
            url + endpoint, params={"f": "json", **kwargs}, timeout=180
        )
        response.raise_for_status()
        d = response.json()
        if "error" in d:
            raise ValueError(d["error"]["code"])
        return d

    meta = get()
    oid = meta["objectIdField"]
    if not set(field.split(",")) <= {f["name"] for f in meta["fields"]}:
        raise ValueError("Missing allowed parcel or PAD field")
    count = get("/query", **params(c, pad), returnCountOnly="true")["count"]
    ids = sorted(
        get("/query", **params(c, pad), returnIdsOnly="true")["objectIds"] or []
    )
    assert len(set(ids)) == len(ids) == count
    print(c, path.suffix, count, flush=True)
    rows = []

    def page(keys):
        try:
            data = get(
                "/query",
                objectIds=",".join(map(str, keys)),
                outFields=field,
                returnGeometry="true",
                outSR=4326,
                f="geojson",
                geometryPrecision=7,
                **({"maxAllowableOffset": 0.00002} if pad else {}),
            )
            features = data["features"]
            assert len(features) == len(keys)
            for f in features:
                if not set(f["properties"]) <= set(field.split(",")) | {oid}:
                    raise RuntimeError("Unexpected attributes in response")
            return features
        except (requests.RequestException, ValueError, AssertionError):
            if len(keys) == 1:
                raise
            j = len(keys) // 2
            return page(keys[:j]) + page(keys[j:])

    for i in range(0, count, 200):
        rows.extend(page(ids[i : i + 200]))
    assert len(rows) == count
    path.write_text(json.dumps(rows))
    print(c, path.suffix, "complete", flush=True)
    return rows


@lru_cache(None)
def fit(c):
    a, b, x, y = WINDOWS[c]
    return {
        k: v for k, v in us.floor((b + y) / 2, (a + x) / 2).items() if k != "stations"
    }


@lru_cache(None)
def tribal():
    path = br.fetch(
        "ai.zip",
        "https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/tl_2025_us_aiannh.zip",
    )
    with fiona.open("zip://" + str(path)) as src:
        land = sh.union_all(
            [shape(f.geometry).buffer(0) for f in src.filter(bbox=(-123, 43, -121, 46))]
        )
    assert not land.is_empty
    sh.prepare(land)
    return land


def grid(ds, g):
    win = west.geometry_window(ds, [g], pad_x=2, pad_y=2)
    t = ds.window_transform(win)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    mask = west.geometry_mask([g], z.shape, t, invert=True)
    if not mask.any() or not np.isfinite(z[mask]).all():
        raise ValueError("incomplete DEM")
    return z, mask, t


def inventory(c, ds, counts):
    fees = fetch(c, True)
    parts = [
        (f["properties"]["Own_Name"], g)
        for f in fees
        if f["properties"]["Own_Type"] != "PVT"
        for g in sh.get_parts(w.projected(f))
    ]
    tree = sh.STRtree([g for _, g in parts])
    sh.prepare(tree.geometries)
    rows = fetch(c, False)
    counts["records"] = len(rows)
    polygons = [
        (str(r["properties"][source(c)[1]] or "").strip(), shape(r["geometry"]))
        for r in rows
        if r["geometry"]
    ]
    zone = box(*WINDOWS[c])
    duplicates = Counter(i for i, _ in polygons)
    lots = {}
    floor = fit(c)
    threshold = (
        floor["floor_m"] - floor["se_m"] if floor["floor_m"] is not None else -np.inf
    )
    for pid, poly in polygons:
        if not zone.contains(poly.centroid):
            continue
        g = west.to_metres(poly, UTM).buffer(0)
        if g.geom_type != "Polygon" or g.area < 40 * west.ACRE:
            continue
        counts["screened"] += 1
        if (
            duplicates[pid] != 1
            or not re.fullmatch("[A-Z0-9 -]{5,32}", pid)
            or not re.search("[0-9]{3}", pid)
        ):
            counts["invalid_id"] += 1
            continue
        if tribal().intersects(poly):
            counts["tribal"] += 1
            continue
        near = tree.geometries[tree.query(g)]
        if (
            sh.covers(near, g).any()
            or sum(p.intersection(g).area for p in near[sh.intersects(near, g)])
            > 0.01 * g.area
        ):
            counts["public"] += 1
            continue
        counts["private"] += 1
        if not box(*ds.bounds).contains(g.buffer(60)):
            counts["outside_dem"] += 1
            continue
        z, mask, _ = grid(ds, g)
        elev = z[mask]
        if (
            float(elev.max()) - max(float(elev.min()), threshold)
            >= CFG["minimum_vertical_m"]
        ):
            lots[pid] = g
    counts["above_floor"] = len(lots)
    return lots, tree, parts


def screen(c):
    counts = Counter()
    rows = []
    with rasterio.open(w.mosaic(c)) as ds:
        lots, tree, parts = inventory(c, ds, counts)
        print(c, counts, flush=True)
        roads = w.roads(c)
        for ids, g in br.candidates(lots):
            if len(ids) > 1 and g.area > 2000000:
                continue
            counts["singles" if len(ids) == 1 else "pairs"] += 1
            road = br.distance(roads, g)
            if road > CFG["road_limit_m"]:
                counts["road"] += 1
                continue
            center = west.from_metres(g.centroid, UTM)
            z, mask, _t = grid(ds, g)
            low, high = float(z[mask].min()), float(z[mask].max())
            local = us.floor(center.y, center.x)
            if local["floor_m"] is not None and high - local["floor_m"] < CFG[
                "minimum_vertical_m"
            ] - max(CFG["discretion_margin_m"], local["se_m"] * CFG["near_floor_se"]):
                counts["floor"] += 1
                continue
            agencies = {
                parts[i][0] for i in tree.query(g, predicate="dwithin", distance=50)
            }
            rows.append(
                {
                    "county": c,
                    "parcel": " + ".join(ids),
                    "geometry": w.geo(g),
                    "low": low,
                    "high": high,
                    "lat": center.y,
                    "lon": center.x,
                    "m2": g.area,
                    "road_m": road,
                    "usfs_adjacent": "USFS" in agencies,
                    "blm_adjacent": "BLM" in agencies,
                    "public_adjacent": bool(agencies),
                }
            )
    print(c, counts, len(rows), flush=True)
    (CACHE / (c + ".queue")).write_text(json.dumps({"counts": counts, "rows": rows}))


def decide(row):
    result = us.evaluate(
        dict(
            row,
            transport=row["cat"]["feasible"],
            vert_above_floor_m=row["vert_above_snowline_m"],
            models={CFG["active"]: {"days_without_refill": row["capacity_days"]}},
        )
    )
    gates = result["gates"]
    gates["vertical"] = us.gate(row["drop"], CFG["minimum_vertical_m"])
    tier, binding = result["tier"], result["binding_gate"]
    if not gates["vertical"]["pass"]:
        tier, binding = "fail", "vertical"
    shortfall = None
    misses = [k for k, m in gates.items() if m["pass"] is not True]
    if len(misses) == 1 and misses[0] in {"vertical", "floor", "intermediate"}:
        key = misses[0]
        margin = gates[key]["margin"]
        if (
            margin is not None
            and -CFG["discretion_margin_m"] <= margin < 0
            and (row["ski_ac_above_floor"] or 0) > 0
        ):
            tier, binding, shortfall = "discretion", key, -margin
    gates["cat"] = gates.pop("transport")
    row.update(
        tier=tier,
        passed=tier == "pass",
        binding_gate="cat" if binding == "transport" else binding,
        shortfall_m=shortfall,
        gates={k: g["pass"] for k, g in gates.items()},
        floor_verdict={None: "unverified", True: "pass", False: "fail"}[
            gates["floor"]["pass"]
        ],
        return_tier="pass" if gates["intermediate"]["pass"] else tier,
    )


def evaluate(c):
    d = json.loads((CACHE / (c + ".queue")).read_bytes())
    with rasterio.open(w.mosaic(c)) as ds:
        for v in d["rows"]:
            lat, lon = v["lat"], v["lon"]
            g = w.projected(v)
            z, mask, t = grid(ds, g)
            terrain = west.terrain(ds, g, lat, lon)
            cal = terrain.pop("calibration")
            low, high = float(z[mask].min()), float(z[mask].max())
            ret = float(west.segment_return(z, mask, t.a, local=g, dst=t))
            terrain.update(low=low, high=high, drop=high - low, return_15_25_m=ret)
            v.update(terrain)
            v.update(
                floor_m=cal["floor_m"],
                se_m=cal["se_m"],
                floor_stations=cal["n"],
                vert_above_snowline_m=cal["vert_above_floor_m"],
                ski_ac_above_floor=cal["ski_ac_above_floor"],
                capacity_days=cal["models"][CFG["active"]]["days_without_refill"],
                pilot_capacity_days=cal["gross_models"]["commercial_cat"][
                    "days_without_refill"
                ],
            )
            decide(v)
            print(
                c,
                v["parcel"],
                v["tier"],
                v["binding_gate"],
                ret,
                v["floor_m"],
                v["vert_above_snowline_m"],
                v["gates"],
                flush=True,
            )
    (CACHE / (c + ".results")).write_text(json.dumps(d, allow_nan=False))


def distinct_pass_sites(rows):
    sites = []
    for row in rows:
        if not row["passed"]:
            continue
        group = {(row["county"].split()[0], i) for i in row["parcel"].split(" + ")}
        keep = []
        for site in sites:
            if group & site:
                group.update(site)
            else:
                keep.append(site)
        sites = keep + [group]
    return len(sites)


def publish():
    screened = {}
    rows = []
    for c in WINDOWS:
        data = json.loads((CACHE / (c + ".results")).read_bytes())
        stats = Counter(data["counts"])
        counts = Counter()
        for v in data["rows"]:
            decide(v)
            counts[v["tier"]] += 1
            if v["tier"] == "fail":
                continue
            station = min(
                (s for s in us.inventory() if us.annual(s)),
                key=lambda s: us.sl.distance(
                    (v["lat"], v["lon"]), us.inventory()[s][2]
                ),
            )
            weather = us.storm(station)
            pid = (
                "CC-" + FIPS[c] + "-" + v["parcel"].replace(" + ", "-").replace(" ", "")
            )
            parcel = w.projected(v)
            center = west.from_metres(parcel.centroid, UTM)
            v.update(
                m2=round(parcel.area),
                lat=round(center.y, 6),
                lon=round(center.x, 6),
                snowrecon_id=pid,
                area="Central Cascades, " + c.split()[0] + " Co., OR",
                deck=OUT.name,
                score=None,
                station=weather["ghcn_id"],
                station_km=us.sl.distance(
                    (v["lat"], v["lon"]), us.inventory()[station][2]
                ),
                pilot_storm_days=weather["snwd"]["interval"],
                covered_return_m=w.covered_return(v),
            )
            rows.append(v)
        counts["fail"] += stats["road"] + stats["floor"]
        screened[c] = {
            "Central Cascades": {
                "records": stats["records"],
                "screened": stats["screened"],
                "private": stats["private"],
                "public": stats["public"],
                "tribal": stats["tribal"],
                "invalid_id": stats["invalid_id"],
                "outside_dem": stats["outside_dem"],
                "above_floor": stats["above_floor"],
                "pairs": stats["pairs"],
                "steep_rejects": sum(
                    v["binding_gate"] == "steep" and v["tier"] == "fail"
                    for v in data["rows"]
                ),
                "tiers": counts,
                "published": sum(counts.values()) - counts["fail"],
            }
        }
    rows.sort(key=w.rank)
    for i, v in enumerate(rows, 1):
        v["deck_rank"] = i
    w.publish_neighbors(rows)
    for p in (OUT / "neighbors").glob("*.json"):
        if p.stem not in {v["snowrecon_id"] for v in rows}:
            p.unlink()
    result = {
        "rows": rows,
        "screened": screened,
        "passes": sum(v["passed"] for v in rows),
        "distinct_pass_sites": distinct_pass_sites(rows),
    }
    (OUT / "index.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )


def main(action):
    setup()
    fits = {c: fit(c) for c in WINDOWS}
    path = CACHE / "fits.json"
    if action == "fits":
        path.write_text(json.dumps(fits, indent=2))
        print(path.read_text())
        return
    if not path.exists() or json.loads(path.read_bytes()) != fits:
        raise ValueError("Run fits first and publish the current fit table")
    if action == "fetch":
        for c in WINDOWS:
            fetch(c, False)
            fetch(c, True)
    elif action == "screen":
        for c in WINDOWS:
            screen(c)
            evaluate(c)
    elif action == "publish":
        publish()
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(sys.argv[1])
