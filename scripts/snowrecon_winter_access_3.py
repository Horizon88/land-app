"""Evidence-only winter access replay. No writes to eligibility or scoring inputs."""

import hashlib, json, math, os, shutil, subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from unittest.mock import patch

import fiona, requests
from pyproj import Transformer
import shapely as sh
from shapely.ops import transform, nearest_points
import snowrecon_winter_access as w

ROOT = w.ROOT
WORK = Path(os.environ.get("WINTER3_WORK", ".west/winter-access-3"))
OUT = ROOT / "data/snowrecon_us_winter_access_3.json"
DISPLAY = ROOT / "docs/snowrecon_us/winter-access-3.json"
PINS = {
    "MT": "27b4eb8c95b530c3442a0e2322d4c637d82ae0c9",
    "ID": "c85dcc26b1573e11ae66fc1d33b34399abaebb55",
    "WA": "272f24ad74b808e449c4adbda9e8b07ce90848f9",
}
WY = ROOT / "data/snowrecon_us_wy_terrain_first.json"
AK = w.OUT / "alaska/anchorage.json"
DOT = (
    "https://services.arcgis.com/r4A0V7UzH9fcLVvv/arcgis/rest/services/Winter_Maint_Routes/FeatureServer/0"
)
MOA = "https://services2.arcgis.com/Ce3DhLRthdwbHlfF/arcgis/rest/services/Street_Winter_Maintenance_Hosted/FeatureServer/0"
CHELAN = "https://www.arcgis.com/sharing/rest/content/items/c61a5252b1f842c989a3fb71a2473b5a/data"
COUNTY = {
    "Natrona": "https://maps.casperwy.gov/nrgisc/rest/services/Transportation/Snow_Routes/MapServer",
    "Skagit": "https://geo.skagitcountywa.gov/server/rest/services/PublicWorks/SnowPlowPriorityWebMap/MapServer",
    "Chelan": "https://atlas.co.chelan.wa.us/arcgis/rest/services/PW/CCRoadStats/MapServer",
}
LAYERS = {
    **w.LAYERS,
    "AKDOT&PF": (DOT, "Winter_Maint_Priority IN (1,2,3,4)", "Winter_Maint_Priority"),
    "Anchorage MOA": (
        MOA,
        "WINTER_MAINTENANCE_AGENCY_CODE IN ('MOA','MOA-ARDSA','CBERRRSA','Girdwood Valley SA')",
        "WINTER_MAINTENANCE_AGENCY_CODE",
    ),
}
SERVICE = {"MDT", "WSDOT", "AKDOT&PF", "Anchorage MOA", "Chelan County"}
STATE = {
    "MT": ["MDT"],
    "WA": ["WSDOT"],
    "ID": ["ITD reporting"],
    "WY": ["WYDOT routes"],
    "AK": ["AKDOT&PF", "Anchorage MOA"],
}


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")


def guard():
    WORK.mkdir(exist_ok=True, parents=True)
    used = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    free = shutil.disk_usage(ROOT).free
    if free <= 4 * 2**30 + 16000000 or used > 200000000:
        raise RuntimeError("disk guard")
    return free, used


def shard(state):
    key = "docs/snowrecon_us/r2-shadow/" + state.lower() + ".json"
    p = ROOT / key
    if p.exists():
        return read(p)["rows"]
    return json.loads(subprocess.check_output(["git", "show", PINS[state] + ":" + key], cwd=ROOT))["rows"]


def wy_lots(data):
    ids = [k for s in data["site_examples"] for k in s["example"]["ids"]]
    url = data["sources"]["parcel_service"] + "/query"
    params = dict(
        f="geojson",
        outFields="parcelnb",
        outSR=4326,
        geometryPrecision=8,
        where="parcelnb IN (" + ",".join(map(repr, ids)) + ")",
        returnGeometry="true",
    )
    path = WORK / "wy"
    if not path.exists():
        response = requests.get(url, params=params, timeout=45).json()
        if any(set(f["properties"]) != {"parcelnb"} for f in response["features"]):
            raise ValueError("fields")
        save(path, response)
    features = read(path)["features"]
    lots = {f["properties"]["parcelnb"]: sh.geometry.shape(f["geometry"]) for f in features}
    if len(lots) != len(features) or set(lots) != set(ids):
        raise ValueError("Ambiguous Wyoming ID")
    return lots


def targets():
    table = read(ROOT / "data/snowrecon_us_r2_decision_table.json")["rows"]
    by = {(s, tuple(r["parcels"])): r for s in PINS for r in shard(s)}
    groups = [(s, g) for s in PINS for g in table[s]["sites_by_lot_count"]]
    for s, g in sorted(groups, key=lambda item: 0 if item[0] == "MT" else len(item[1]))[:25]:
        r = by[s, tuple(g)]
        yield dict(
            key=r["snowrecon_id"],
            state=s,
            ids=g,
            counties=r["area"].split(", ")[:-1],
            geometry=r["geometry"],
        )
    data = read(WY)
    lots = wy_lots(data)
    for site in data["site_examples"]:
        r = site["example"]
        poly = sh.union_all([lots[k] for k in r["ids"]])
        if not poly.is_valid or poly.geom_type != "Polygon":
            raise ValueError("WY geometry")
        yield dict(
            key="WY-" + "-".join(r["ids"]),
            state="WY",
            ids=r["ids"],
            counties=r["counties"],
            geometry=sh.geometry.mapping(poly),
        )
    for r in read(AK)["rows"]:
        if r["terrain_ready"] and r["site_id"] == r["snowrecon_id"]:
            yield dict(
                key=r["site_id"],
                state="AK",
                ids=r["parcel"].split(" + "),
                counties=["Anchorage"],
                geometry=r["geometry"],
            )


def frame(r):
    g = sh.geometry.shape(r["geometry"])
    crs = 32631 + math.floor(g.centroid.x / 6)
    fwd = Transformer.from_crs(4326, crs, always_xy=True).transform
    inv = Transformer.from_crs(crs, 4326, always_xy=True).transform
    p = transform(fwd, g)
    return p, transform(inv, p.buffer(30000).envelope).bounds, fwd, inv


def source(key, bounds):
    url, where, field = LAYERS[key]
    query = dict(
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, bounds)),
        inSR=4326,
        outSR=4326,
        where=where,
        spatialRel="esriSpatialRelIntersects",
        f="json",
        returnCountOnly="true",
    )
    info = dict(
        name=key,
        url=url + "/query",
        query=query,
        role="maintenance" if key in SERVICE else "context",
        hits=None,
        status="unavailable",
    )
    try:

        def fetch(q):
            res = requests.get(info["url"], params=q, timeout=20)
            res.raise_for_status()
            return res.json()

        n = info["hits"] = fetch(query)["count"]
        features = []
        if key in SERVICE and n:
            geo = dict(query, f="geojson", outFields=field, returnGeometry="true")
            del geo["returnCountOnly"]
            info["geometry_query"] = geo
            if n > 1500:
                info["batch_size"] = 800
                geo["orderByFields"] = "OBJECTID ASC"
                for i in range(0, n, 800):
                    features.extend(
                        f["geometry"]
                        for f in fetch(dict(geo, resultOffset=i, resultRecordCount=800))["features"]
                    )
            else:
                features = [f["geometry"] for f in fetch(geo)["features"]]
            if len(features) != n or not all(features):
                raise ValueError("partial")
        info["status"] = "checked" if n else "not found"
        return info, features
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return info, []


def acquire(r):
    guard()
    path = WORK / (r["key"] + ".source")
    if path.exists():
        return
    p, bounds, fwd, inv = frame(r)
    logs = []
    geometry = {}
    for name in STATE[r["state"]] + ["MVUM roads"]:
        bbox = bounds if name != "MVUM roads" else sh.geometry.shape(r["geometry"]).buffer(0.01).bounds
        info, features = source(name, bbox)
        logs.append(info)
        if features:
            geometry[name] = features
    logs.extend(w.osm(r))
    data = dict(sources=logs, geometry=geometry)
    print(r["key"], [(x["name"], x["hits"], x["status"]) for x in logs], flush=True)
    save(path, data)
    guard()


def init():
    guard()
    w.WORK = WORK
    w.guard = guard


def catalog(pair):
    county, state = pair
    query = dict(
        q=(
            county + " street maintenance"
            if state == "AK"
            else f'"{county} County" {w.NAMES[state]} (plow OR "snow routes" OR "winter maintenance")'
        ),
        num=50,
        f="json",
    )
    log = dict(
        name=county + " catalog",
        url=w.SEARCH,
        query=query,
        hits=None,
        status="unavailable",
        role="discovery",
    )
    try:
        n = requests.get(w.SEARCH, params=query, timeout=16).json()["total"]
        log.update(hits=n, status="checked" if n else "not found")
    except (ValueError, KeyError, requests.RequestException):
        pass
    result = [log]
    if county in COUNTY:
        layer = dict(
            name=county + " map",
            url=COUNTY[county],
            query=dict(f="json"),
            hits=None,
            status="unavailable",
            role="discovery",
        )
        try:
            d = requests.get(layer["url"], params=layer["query"], timeout=16).json()
            layer.update(status="checked", hits=len(d["layers"]))
            print(county, [(l["name"], l["id"]) for l in d["layers"]], flush=True)
        except (ValueError, KeyError, requests.RequestException):
            pass
        result.append(layer)
    save(WORK / (county + ".catalog"), result)


def chelan():
    info = dict(
        name="Chelan County",
        url=CHELAN,
        query=dict(f="json"),
        role="maintenance",
        hits=None,
        status="unavailable",
        selection="Snowplow Routes, priority 1–3",
    )
    geo = []
    try:
        layers = requests.get(CHELAN, params=info["query"], timeout=20).json()["operationalLayers"]
        item = next(l for l in layers if l["title"] == "Snowplow Routes")["featureCollection"]["layers"][0]
        epsg = item["layerDefinition"]["extent"]["spatialReference"]["latestWkid"]
        inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
        geo = [
            sh.geometry.mapping(transform(inv, sh.MultiLineString(f["geometry"]["paths"])))
            for f in item["featureSet"]["features"]
            if f["attributes"]["Priority"] in ("1", "2", "3")
        ]
        info.update(hits=len(geo), status="checked")
    except (KeyError, StopIteration, ValueError, requests.RequestException):
        pass
    save(WORK / "chelan-layer", dict(info=info, geometry=geo))


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(w.a.mt.CACHE / "tl_2025_us_county.zip")) as ds:
        return {f.properties["GEOID"]: sh.geometry.shape(f.geometry) for f in ds}


def prefetch(rows):
    w.counties = counties
    codes = sorted({c for r in rows for c in w.county_codes(frame(r)[1])})
    for c in codes:
        guard()
        try:
            print(c, w.archive(c).stat().st_size, flush=True)
        except requests.RequestException:
            print("missing road", c, flush=True)


def indexed_match(roads, features, classes, match):
    """Use #249 on local subsets. A remote line cannot affect the 12 m band."""
    if len(features) < 1000:
        return match(roads, features, classes)
    tree = sh.STRtree(features)
    result = {}
    for i, (kind, line) in enumerate(roads):
        if kind not in classes or line.length < 60:
            continue
        ids = tree.query(line, predicate="dwithin", distance=12.01)
        if len(ids):
            spans = match([(kind, line)], [features[k] for k in sorted(ids)], classes)
            if spans:
                result[i] = spans[0]
    return result


def route_for(roads, p, features, source, inv):
    name = source["name"] if source else None
    local = name in ("Chelan County", "Anchorage MOA")
    # Preserve #249's sustained overlap threshold and routes. County service
    # polygons may cover local streets as well as primary and secondary roads.
    match = w.match
    with patch.object(w, "SERVICE", SERVICE), patch.object(
        w,
        "match",
        lambda roads, features, classes: indexed_match(
            roads, features, w.CLASSES[:3] if local else classes, match
        ),
    ):
        result = w.approach(roads, p, features, source, inv)
    result["target_source"] = name
    if result["segments"]:
        lon, lat = result["segments"][0]["line"][0]
        point = sh.Point(lon, lat)
        result["road_start"] = [point.x, point.y]
    return result


def compute(r):
    guard()
    key = r["key"]
    path = WORK / (key + ".route")
    if path.exists():
        return read(path)
    evidence = read(WORK / (key + ".source"))
    logs = evidence["sources"]
    geo = evidence["geometry"]
    for county in r["counties"]:
        logs.extend(read(WORK / (county + ".catalog")))
        if county == "Chelan":
            layer = read(WORK / "chelan-layer")
            logs.append(layer["info"])
            geo["Chelan County"] = layer["geometry"]
    p, bounds, fwd, inv = frame(r)
    roads, network = w.roads(bounds, fwd)
    paths = []
    for source in logs:
        name = source["name"]
        if source["role"] != "maintenance" or not geo.get(name):
            continue
        features = [transform(fwd, sh.geometry.shape(g)) for g in geo[name]]
        source["geometry_sha256"] = hashlib.sha256(
            json.dumps(geo[name], separators=(",", ":")).encode()
        ).hexdigest()
        paths.append(route_for(roads, p, features, source, inv))
    if not paths:
        paths.append(route_for(roads, p, [], None, inv))
    for route in paths:
        if route.get("road_start"):
            start = sh.Point(*fwd(*route["road_start"]))
            edge = nearest_points(p.boundary, start)[0]
            route["connector"] = [list(inv(*edge.coords[0])), route["road_start"]]
    best = best_path(paths)
    selected = paths[best]
    out = dict(
        snowrecon_id=key.replace("WY-", "WY-SNOW-", 1) if r["state"] == "WY" else key,
        parcels=r["ids"],
        state=r["state"],
        counties=r["counties"],
        sources=logs + network,
        paths=paths,
        selected=best,
        nearest_published_plowed_m=selected["nearest_published_plowed_m"],
        access_winter_status=selected["access_winter_status"],
    )
    print(
        key,
        len(roads),
        [(v["target_source"], v["destination"], v["nearest_published_plowed_m"]) for v in paths],
        flush=True,
    )
    save(path, out)
    return out


def routing(rows):
    w.counties = counties
    for r in rows:
        compute(r)


def local_osm(rows):
    """Check local Geofabrik extracts when Overpass is unavailable. Never export tags."""
    for state, region in [("MT", "montana"), ("ID", "idaho"), ("WY", "wyoming")]:
        path = Path.home() / ".cache/snowrecon/us-controls" / (region + ".pbf")
        if not path.exists():
            continue
        import osmium

        keys = ["seasonal", "winter_road", "access:conditional", "snowplowing"]
        bounds = {
            r["key"]: sh.geometry.shape(r["geometry"]).buffer(0.01).bounds
            for r in rows
            if r["state"] == state
        }
        counts = dict.fromkeys(bounds, 0)
        ways = (
            osmium.FileProcessor(str(path))
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter(*keys))
        )
        for way in ways:
            if "highway" not in way.tags:
                continue
            nodes = [(v.lon, v.lat) for v in way.nodes if v.location.valid()]
            for key, (x, y, X, Y) in bounds.items():
                if any(x <= lon <= X and y <= lat <= Y for lon, lat in nodes):
                    counts[key] += 1
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1048576), b""):
                digest.update(block)
        for key, n in counts.items():
            save(
                WORK / (key + ".osm"),
                dict(
                    name="OpenStreetMap / Geofabrik",
                    role="context",
                    hits=n,
                    status="checked",
                    url=f"https://download.geofabrik.de/north-america/us/{region}-latest.osm.pbf",
                    sha256=digest.hexdigest(),
                    query=dict(highway=True, any_key=keys, node_bbox=bounds[key]),
                ),
            )


def require(ok):
    if not ok:
        raise ValueError("Invalid winter access evidence")


def best_path(paths):
    return min(
        range(len(paths)),
        key=lambda i: (
            paths[i]["nearest_published_plowed_m"]
            if paths[i]["nearest_published_plowed_m"] is not None
            else math.inf
        ),
    )


def validate(row):
    sources = row["sources"]
    refs = {
        s["name"]: s
        for s in sources
        if s["role"] == "maintenance" and s["status"] == "checked" and s["hits"]
    }
    require(all(s["url"].startswith("https://") and s["query"] and "hits" in s for s in sources))
    require(
        set(refs)
        <= set(STATE[row["state"]]) | ({"Chelan County"} if "Chelan" in row["counties"] else set())
    )
    require([v["target_source"] for v in row["paths"]] == (list(refs) or [None]))
    for name, s in refs.items():
        require(name in SERVICE and s["hits"] > 0 and len(s["geometry_sha256"]) == 64)
        if name == "Chelan County":
            require(s["url"] == CHELAN and s["query"] == dict(f="json"))
        else:
            url, where, field = LAYERS[name]
            require(
                s["url"] == url + "/query"
                and s["query"]["where"] == where
                and s["geometry_query"]["where"] == where
                and s["geometry_query"]["outFields"] == field
            )
    for v in row["paths"]:
        seg = v["segments"]
        gap = v["boundary_gap_m"]
        require(gap >= 0 and seg and v["connector"][1] == seg[0]["line"][0])
        name = v["target_source"]
        for i, t in enumerate(seg):
            require(t["class"] in w.CLASSES and t["length_m"] > 0 and len(t["line"]) >= 2)
            require(not i or seg[i - 1]["line"][-1] == t["line"][0])
            if t["source"] is not None:
                require(t["source"] == name and name in refs and i == len(seg) - 1)
                require(t["class"] in w.CLASSES[: 3 if name in ("Chelan County", "Anchorage MOA") else 2])
        require(v["length_m"] == sum(t["length_m"] for t in seg))
        require(v["local_m"] == sum(t["length_m"] for t in seg if t["class"] == "S1400"))
        missing = gap + sum(t["length_m"] for t in seg if not t["source"])
        require(v["unverified_m"] == missing)
        reached = bool(seg[-1]["source"])
        require(reached == (v["destination"] == "winter route"))
        status = ("partly_plowed" if missing else "plowed") if reached else "unknown"
        require(v["access_winter_status"] == status)
        distance = v["nearest_published_plowed_m"]
        require(math.isclose(distance, missing, abs_tol=1e-8) if reached else distance is None)
    require(row["selected"] == best_path(row["paths"]))
    for key in ("access_winter_status", "nearest_published_plowed_m"):
        require(row[key] == row["paths"][row["selected"]][key])


def projection(rows):
    out = {}
    for r in rows:
        validate(r)
        v = r["paths"][r["selected"]]
        out[r["snowrecon_id"]] = {
            **{
                k: v[k]
                for k in (
                    "destination",
                    "length_m",
                    "local_m",
                    "boundary_gap_m",
                    "target_source",
                    "access_winter_status",
                    "nearest_published_plowed_m",
                )
            },
            "segments": [{k: s[k] for k in ("class", "length_m", "source")} for s in v["segments"]],
            "sources": [
                {k: s[k] for k in ("name", "role", "url", "query", "hits")}
                for s in r["sources"]
                if s["role"] != "network"
            ],
        }
    require(len(out) == len(rows) == 36)
    return out


def publish(rows, initial):
    results = []
    for r in rows:
        result = read(WORK / (r["key"] + ".route"))
        osm = WORK / (r["key"] + ".osm")
        if osm.exists():
            result["sources"].append(read(osm))
        results.append(result)
    display = projection(results)
    free, scratch = guard()
    bundle = dict(
        method="TIGER 2025, shared vertices within a 30 km buffered site envelope. From nearest road contact to first maintained edge per agency, plus straight boundary gap. Segment lengths include the first target edge. Require 60 m overlap within 12 m. Source names reference each site’s query log. Unknown routes show highway fallback or reachable stub only. No legal access or current clearance inferred.",
        limitations="ITD reporting is not service. County catalog hits are discovery only. Unavailable sources are recorded with null hits or unavailable status. Local OpenStreetMap extracts where present are context only (© OpenStreetMap contributors, ODbL). No inference from absence.",
        free_before=initial,
        free_after=free,
        scratch_bytes=scratch,
        rows=results,
    )
    save(OUT, w.stamped(OUT.relative_to(ROOT).as_posix(), bundle))
    save(DISPLAY, display)


def main():
    init()
    initial = guard()[0]
    if any(WORK.iterdir()):
        raise RuntimeError("Use a fresh WINTER3_WORK directory to avoid stale routes")
    rows = list(targets())
    prefetch(rows)
    chelan()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(catalog, sorted({(c, r["state"]) for r in rows for c in r["counties"]})))
        list(pool.map(acquire, rows))
    local_osm(rows)
    routing(rows)
    publish(rows, initial)


if __name__ == "__main__":
    main()
