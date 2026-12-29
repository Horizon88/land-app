"""Bounded TIGER 2025 network approaches to published winter service. Display only."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import heapq, json, math, shutil, sys
import fiona
import numpy as np
import requests
import shapely as sh
from shapely.ops import transform, nearest_points
from pyproj import Transformer
import snowrecon_core as core
import snowrecon_site_profiles as profiles
from snowrecon_inputs import stamped, payload

a = profiles.a
ROOT = a.ROOT
WORK = ROOT / ".west/b2"
WEST = "mtidwy-assemblies"
PNW = "pnw-assemblies"
OUT = ROOT / "docs/snowrecon_us"
RADIUS = 30000
SEARCH = "https://www.arcgis.com/sharing/rest/search"
MVUM = "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_01/MapServer/"
TIGER = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/"
# Reject seasonal, unassigned and ambiguous classes rather than treating every highway as serviced.
LAYERS = {
    "MDT": (
        profiles.MDT,
        "STATE_MAINTAINED='Yes' AND STATUS='Active' AND CC_LOS_ID IN (1,2,3,4)",
        "CC_LOS_ID",
    ),
    "Kalispell": (profiles.PARK, "1=1", "OBJECTID"),
    "ITD reporting": (
        "https://gisp.itd.idaho.gov/server/rest/services/GDWarehouse/RoadNetwork_Other/FeatureServer/7",
        "1=1",
        "OBJECTID",
    ),
    "Valley priorities": (
        "https://services6.arcgis.com/ikurHvtarxfN6u3u/arcgis/rest/services/CountyRoadMaint_NonCollector/FeatureServer/0",
        "1=1",
        "OBJECTID",
    ),
    "WYDOT routes": (
        "https://services1.arcgis.com/e5t4ywWgRBNUuDeU/arcgis/rest/services/WYDOT_Snow_Plow_Routes/FeatureServer/0",
        "1=1",
        "FID",
    ),
    "WSDOT": (
        "https://data.wsdot.wa.gov/arcgis/rest/services/Shared/MaintenanceData/MapServer/1",
        "TreatementGoal IN ('1','2','3')",
        "TreatementGoal",
    ),
    "King sanding": (
        "https://services.arcgis.com/Ej0PsM5Aw677QF1W/arcgis/rest/services/SANDING_ROUTE_LINE_1257/FeatureServer/0",
        "1=1",
        "Categories",
    ),
    "MVUM roads": (MVUM + "1", "1=1", "OBJECTID"),
    "MVUM trails": (MVUM + "2", "1=1", "OBJECTID"),
}
SERVICE = {"MDT", "WSDOT"}
STATE = {"ID": ["ITD reporting"], "MT": ["MDT", "Kalispell"], "WY": ["WYDOT routes"], "WA": ["WSDOT"]}
COUNTY = {"Valley, ID": ["Valley priorities"], "King, WA": ["King sanding"]}
QUERIES = {
    "MT": "Montana MDT snow plow",
    "WA": '"snow and ice" WSDOT',
    "WY": "WYDOT winter maintenance",
    "ID": "Idaho ITD winter maintenance",
}
NAMES = dict(MT="Montana", ID="Idaho", WA="Washington", WY="Wyoming")


def guard():
    space = shutil.disk_usage(ROOT).free
    used = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if space < 2 * 2**30 or used > 200_000_000:
        raise RuntimeError("Disk guard")
    return space, used


def targets(deck):
    rows = a.read(OUT / deck / "index.json")["rows"]
    if deck == PNW:
        return [
            next(r for r in rows if r["area"] == area and r["tier"] in ("pass", "discretion"))
            for area in ("Lewis, WA", "Cowlitz, WA", "King, WA")
        ]
    by_id = {a.identity(r): r for r in rows}
    return [by_id[s["representative"]] for s in a.read(OUT / deck / "sites.json")["sites"]]


def frame(r):
    crs = 32610 if r["area"].endswith("WA") else 32612
    fwd = Transformer.from_crs(4326, crs, always_xy=True).transform
    inv = Transformer.from_crs(crs, 4326, always_xy=True).transform
    p = transform(fwd, sh.geometry.shape(r["geometry"]))
    crop = sh.box(*p.buffer(RADIUS).bounds)
    return p, transform(inv, crop).bounds, fwd, inv


def cached(key, get):
    path = WORK / (a.digest(key) + ".json")
    if not path.exists():
        guard()
        obj = get()
        if len(json.dumps(obj)) + guard()[1] > 200_000_000:
            raise RuntimeError("Scratch limit")
        a.mt.save(path, obj)
    return a.read(path)


def source(key, bounds):
    url, where, field = LAYERS[key]
    params = dict(
        f="json",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, bounds)),
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where=where,
    )

    def get():
        def query(**kw):
            d = requests.get(url + "/query", params={**params, **kw}, timeout=12).json()
            if "error" in d:
                raise ValueError("Service error")
            return d

        n = query(returnCountOnly="true")["count"]
        features = []
        if n and (key in SERVICE or key == "King sanding"):
            data = query(outFields=field, returnGeometry="true", f="geojson")
            features = [f["geometry"] for f in data["features"]]
            if len(features) != n:
                raise ValueError("Incomplete")
        return dict(hits=n, features=features)

    try:
        d = cached([url, params], get)
    except (requests.RequestException, ValueError, KeyError):
        d = dict(hits=None, features=[])
    return (
        dict(
            name=key,
            url=url + "/query",
            query=params,
            hits=d["hits"],
            status="unavailable" if d["hits"] is None else "checked",
            role="maintenance" if key in SERVICE else "context",
        ),
        d["features"],
    )


def discovery(r):
    county, state = r["area"].split(", ")
    for query in [
        QUERIES[state],
        f'"{county} County" {NAMES[state]} (plow OR "snow routes" OR "winter maintenance")',
    ]:
        params = dict(f="json", q=query, num=1)
        try:
            n = cached(params, lambda: requests.get(SEARCH, params=params, timeout=12).json()["total"])
        except (KeyError, ValueError, requests.RequestException):
            n = None
        yield dict(
            name="catalog",
            url=SEARCH,
            query=params,
            hits=n,
            status="unavailable" if n is None else "checked" if n else "not found",
            role="discovery",
        )


def osm_query(r):
    x, y, X, Y = sh.geometry.shape(r["geometry"]).buffer(0.01).bounds
    return f'[out:json][timeout:12];way[highway][~"^(seasonal|winter_road|access:conditional|snowplowing)$"~"."]({y},{x},{Y},{X});out count;'


def osm(r):
    q = osm_query(r)
    guard()
    for url in core.OVERPASS:
        try:
            d = cached(
                [url, q],
                lambda: requests.post(url, data={"data": q}, timeout=15).json()["elements"][0]["tags"][
                    "ways"
                ],
            )
            n = int(d)
        except (requests.RequestException, KeyError, IndexError, ValueError):
            n = None
        yield dict(
            name="OSM winter tags",
            url=url,
            query=q,
            hits=n,
            status="unavailable" if n is None else "checked",
            role="context",
        )
        if n is not None:
            break


def evidence(r):
    path = WORK / (a.identity(r) + ".json")
    if path.exists():
        return a.read(path)
    _, bounds, _, _ = frame(r)
    sources = list(discovery(r))
    geometry = {}
    for key in STATE[r["area"][-2:]] + COUNTY.get(r["area"], []) + ["MVUM roads", "MVUM trails"]:
        info, features = source(
            key,
            bounds if not key.startswith("MVUM") else sh.geometry.shape(r["geometry"]).buffer(0.01).bounds,
        )
        sources.append(info)
        if features:
            geometry[key] = features
    sources.extend(osm(r))
    print(r["area"], [(s["name"], s["hits"]) for s in sources], flush=True)
    data = dict(sources=sources, geometry=geometry)
    if guard()[1] + len(json.dumps(data)) > 200_000_000:
        raise RuntimeError("Scratch limit")
    a.mt.save(path, data)
    return data


def acquire():
    WORK.mkdir(exist_ok=True, parents=True)
    a.mt.save(WORK / "preflight.json", guard()[0])
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(evidence, targets(WEST) + targets(PNW)))


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(a.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["GEOID"]: sh.geometry.shape(f.geometry)
            for f in src
            if f.properties["STATEFP"] in ("30", "16", "56", "53", "41")
        }


def archive(code):
    name = f"tl_2025_{code}_roads.zip"
    path = a.mt.CACHE / name
    if path.exists():
        return path
    path = WORK / name
    if not path.exists():
        guard()
        response = requests.get(TIGER + name, timeout=45)
        response.raise_for_status()
        if guard()[1] + len(response.content) > 200_000_000:
            raise RuntimeError("Scratch")
        path.write_bytes(response.content)
    return path


def county_codes(bounds):
    return sorted(code for code, g in counties().items() if g.intersects(sh.box(*bounds)))


def prefetch():
    for code in sorted({x for r in targets(WEST) + targets(PNW) for x in county_codes(frame(r)[1])}):
        print(code, archive(code).stat().st_size, flush=True)


CLASSES = ("S1100", "S1200", "S1400", "S1500", "S1630", "S1640", "S1740")


def roads(bounds, fwd):
    rows = []
    logs = []
    for code in county_codes(bounds):
        guard()
        file = archive(code)
        start = len(rows)
        with fiona.open("zip://" + str(file), include_fields=["MTFCC"]) as src:
            for f in src.filter(bbox=bounds):
                kind = f.properties["MTFCC"]
                if kind in CLASSES:
                    rows.extend((kind, line) for line in sh.get_parts(sh.geometry.shape(f.geometry)))
        logs.append(
            dict(
                name="TIGER",
                url=TIGER + file.name,
                query=dict(bbox=list(bounds), classes=list(CLASSES)),
                role="network",
                hits=len(rows) - start,
                status="checked",
            )
        )

    def project(xy):
        return np.column_stack(fwd(*xy.T))

    lines = sh.transform(np.array([line for _, line in rows]), project)
    return list(zip([k for k, _ in rows], lines)), logs


def match(rows, features, classes=CLASSES[:2]):
    """Require sustained map agreement along a highway. Never credit a point crossing."""
    if not features:
        return {}
    band = sh.union_all([g.buffer(12) for g in features])
    sh.prepare(band)
    result = defaultdict(list)
    for i, (kind, line) in enumerate(rows):
        if kind not in classes or not band.intersects(line):
            continue
        for piece in sh.get_parts(line.intersection(band)):
            if piece.length >= 60:
                lo, hi = sorted(line.project(sh.Point(piece.coords[j])) for j in (0, -1))
                if hi - lo >= 60 and abs(hi - lo - piece.length) < 0.01:
                    result[i].append((lo, hi))
    return result


def build_graph(rows, polygon, matched):
    # Preserve shared TIGER vertices. No synthetic junctions at grade-separated crossings.
    graph = defaultdict(list)
    goals = set()
    starts = set()
    boundary = polygon.boundary
    lines = np.array([g for _, g in rows])
    distances = sh.distance(lines, boundary)
    gap = min(float(distances[i]) for i, (kind, _) in enumerate(rows) if kind in CLASSES[:3])
    for i, (kind, line) in enumerate(rows):
        cuts = {}
        if kind in CLASSES[:3] and distances[i] <= gap + 1e-6:
            points = sh.get_coordinates(line.intersection(boundary))
            if len(points) == 0:
                points = [nearest_points(line, boundary)[0].coords[0]]
            for xy in points:
                d = line.project(sh.Point(xy))
                cuts[d] = True
        ranges = matched.get(i, [])
        for span in ranges:
            for d in span:
                cuts.setdefault(d, False)
        coords = list(line.coords)
        lengths = np.r_[0, np.cumsum(np.hypot(*np.diff(coords, axis=0).T))]
        entries = list(zip(lengths, coords))
        for d, start in cuts.items():
            xy = line.interpolate(d).coords[0]
            entries.append((d, xy))
            if start:
                starts.add(xy)
        entries.sort()
        for (l, x), (h, y) in zip(entries, entries[1:]):
            if x == y:
                continue
            maintained = any(lo <= (l + h) / 2 <= hi for lo, hi in ranges)
            edge = (kind, maintained)
            graph[x].append((y, edge))
            graph[y].append((x, edge))
            if maintained or (not matched and kind in CLASSES[:2]):
                goals.update([x, y])
    return graph, starts, goals, gap


def shortest(graph, starts, goals):
    queue = [(0, x) for x in sorted(starts)]
    best = {x: 0 for x in starts}
    prev = {}
    while queue:
        d, x = heapq.heappop(queue)
        if d != best[x]:
            continue
        if x in goals:
            trace = []
            while x in prev:
                y, edge = prev[x]
                trace.append((y, x, edge))
                x = y
            return trace[::-1]
        for y, edge in graph[x]:
            length = d + math.dist(x, y)
            if length < best.get(y, math.inf):
                prev[y] = (x, edge)
                best[y] = length
                heapq.heappush(queue, (length, y))
    return None


def verdict(segments, source, gap):
    if not segments or not source:
        return "unknown", None
    if (
        source["name"] not in SERVICE
        or source["role"] != "maintenance"
        or not source["hits"]
        or not source["url"]
        or not source["query"]
    ):
        return "unknown", None
    distance = gap
    for s in segments:
        if s["source"] == source["name"]:
            return (
                "plowed"
                if gap == 0 and all(t["source"] == source["name"] for t in segments)
                else "partly_plowed"
            ), distance
        distance += s["length_m"]
    return "unknown", None


def approach(rows, p, features, source, inv, sanding=False):
    matched = match(rows, features, CLASSES[:3] if sanding else CLASSES[:2])
    graph, starts, goals, gap = build_graph(rows, p, matched)
    path = shortest(graph, starts, goals)
    if path is None and matched:
        matched = {}
        goals = {x for x, edges in graph.items() if any(kind in CLASSES[:2] for _, (kind, _) in edges)}
        path = shortest(graph, starts, goals)
    destination = "winter route" if matched else "highway" if path is not None else "disconnected"
    if path is None:
        # Report the reachable stub only. Never jump a gap in the road graph.
        connected = set(starts)
        queue = list(starts)
        for node in queue:
            for y, _ in graph[node]:
                if y not in connected:
                    queue.append(y)
                    connected.add(y)
        if goals:
            tree = sh.STRtree(sh.points(sorted(goals)))
            pts = sh.points(sorted(connected))
            distances = sh.distance(pts, tree.geometries[tree.nearest(pts)])
            terminal = sorted(connected)[int(np.argmin(distances))]
            path = shortest(graph, starts, {terminal})
    elif path is not None:
        # Include the first road edge at the destination to distinguish reaching
        # an intersection from travelling on an evidenced segment.
        x = path[-1][1] if path else min(starts & goals)
        y, edge = min((y, e) for y, e in graph[x] if (e[1] if matched else e[0] in CLASSES[:2]))
        path.append((x, y, edge))
    segments = []
    for x, y, (kind, covered) in path or []:
        key = source["name"] if covered and matched else None
        if not segments or (segments[-1]["class"], segments[-1]["source"]) != (kind, key):
            segments.append({"class": kind, "source": key, "length_m": 0.0, "line": [list(inv(*x))]})
        segments[-1]["length_m"] += math.dist(x, y)
        segments[-1]["line"].append(list(inv(*y)))
    if sanding:
        return dict(segments=segments, length_m=sum(s["length_m"] for s in segments)) if matched else None
    status, distance = verdict(segments, source, gap)
    return dict(
        segments=segments,
        destination=destination,
        boundary_gap_m=gap,
        length_m=sum(s["length_m"] for s in segments) if segments else None,
        local_m=sum(s["length_m"] for s in segments if s["class"] == "S1400") if segments else None,
        unverified_m=gap + sum(s["length_m"] for s in segments if not s["source"]) if segments else None,
        access_winter_status=status,
        nearest_published_plowed_m=distance,
    )


def route(r):
    guard()
    p, bounds, fwd, inv = frame(r)
    data = evidence(r)
    roads_data, logs = roads(bounds, fwd)
    source = next((s for s in data["sources"] if s["role"] == "maintenance"), None)
    features = (
        [transform(fwd, sh.geometry.shape(g)) for g in data["geometry"].get(source["name"], [])]
        if source
        else []
    )
    result = approach(roads_data, p, features, source, inv)
    result["sanding_path"] = None
    for info in data["sources"]:
        name = info["name"]
        if name in LAYERS:
            info["query"]["returnCountOnly"] = "true"
            if name in data["geometry"]:
                info["geometry_query"] = dict(
                    {k: v for k, v in info["query"].items() if k != "returnCountOnly"},
                    f="geojson",
                    outFields=LAYERS[name][2],
                    returnGeometry="true",
                )
        if name == "King sanding" and name in data["geometry"]:
            lines = [transform(fwd, sh.geometry.shape(g)) for g in data["geometry"][name]]
            result["sanding_path"] = approach(roads_data, p, lines, info, inv, True)
    print(
        r["area"],
        len(roads_data),
        result["destination"],
        result["length_m"],
        result["nearest_published_plowed_m"],
        flush=True,
    )
    return dict(representative=a.identity(r), sources=data["sources"] + logs, **result)


def run():
    for deck in (WEST, PNW):
        for r in targets(deck):
            file = WORK / (a.identity(r) + "-route.json")
            if not file.exists():
                a.mt.save(file, route(r))


METHOD = {
    "network": "2025 TIGER roads touching the site envelope plus 30 km per side, undirected at shared vertices only. Shortest mapped path from the nearest S1100/S1200/S1400 boundary contact. Any off-road gap is separate and unverified. No access rights inferred.",
    "length_m": "Road metres including the first destination edge. Segments combine consecutive identical classes and evidence. WGS84 lines, measured in UTM 10N (WA) or 12N.",
    "local_m": "S1400 metres only. S1500 is a 4WD trail and S1740 a private service road.",
    "nearest_published_plowed_m": "Boundary gap plus network metres to the start of the first matched winter treatment edge. This is a service designation, not observed plowing or a guarantee of passability.",
    "match": "At least 60 m of S1100/S1200 road within 12 m of MDT active winter LOS IDs 1–4 or WSDOT treatment goals 1–3. Conservative map match, not a surveyed alignment. Ambiguous classes omitted.",
    "fallback": "Without a matched route, report the shortest approach to S1100/S1200 only. Disconnected paths end at the reachable vertex closest to a highway vertex. Neither is evidence of plowing.",
    "context": "King sanding is a separate approach including S1400, never plowing evidence. ITD reporting, MVUM, OSM and catalog search counts do not establish maintenance. MVUM and OSM use a 0.01° site buffer. Null hits mean unavailable.",
    "missing": "No verified winter-service geometry found for Idaho or Wyoming, or for the county approaches. See catalog searches and layer queries per site. The Kalispell layer does not cover these MT sites.",
}


def product(deck):
    return f"docs/snowrecon_us/{deck}/winter_access.json"


def publish():
    free, used = guard()
    for deck in (WEST, PNW):
        paths = [a.read(WORK / (a.identity(r) + "-route.json")) for r in targets(deck)]
        data = dict(
            paths=paths,
            method=METHOD,
            free_before=a.read(WORK / "preflight.json"),
            free_after=free,
            scratch_bytes=used,
        )
        validate(deck, data)
        a.mt.save(ROOT / product(deck), stamped(product(deck), data))


def require(ok):
    if not ok:
        raise ValueError("Invalid winter access evidence")


def check_sources(r, sources, bounds):
    county, state = r["area"].split(", ")
    keys = STATE[state] + COUNTY.get(r["area"], []) + ["MVUM roads", "MVUM trails"]
    require([s["name"] for s in sources[: 2 + len(keys)]] == ["catalog", "catalog"] + keys)
    for i, s in enumerate(sources):
        k = s["name"]
        q = s["query"]
        n = s["hits"]
        require(type(n) == int and n >= 0 or n is None)
        require(
            s["status"]
            == ("unavailable" if n is None else "not found" if k == "catalog" and n == 0 else "checked")
        )
        expected = {"name", "role", "status", "hits", "query", "url"}
        if k in LAYERS:
            url, where, field = LAYERS[k]
            box = sh.geometry.shape(r["geometry"]).buffer(0.01).bounds if k.startswith("MVUM") else bounds
            require(
                s["url"] == url + "/query" and s["role"] == ("maintenance" if k in SERVICE else "context")
            )
            params = dict(
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                outSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where=where,
                geometry=q["geometry"],
            )
            require(
                q == dict(params, f="json", returnCountOnly="true")
                and len(q["geometry"].split(",")) == 4
                and all(abs(float(x) - y) < 1e-7 for x, y in zip(q["geometry"].split(","), box))
            )
            if n and (k in SERVICE or k == "King sanding"):
                expected.add("geometry_query")
                require(
                    s["geometry_query"] == dict(params, f="geojson", outFields=field, returnGeometry="true")
                )
        elif k == "catalog":
            term = (
                QUERIES[state]
                if i == 0
                else f'"{county} County" {NAMES[state]} (plow OR "snow routes" OR "winter maintenance")'
            )
            require(s["url"] == SEARCH and q == dict(f="json", q=term, num=1) and s["role"] == "discovery")
        elif k == "OSM winter tags":
            require(s["url"] in core.OVERPASS and q == osm_query(r) and s["role"] == "context")
        else:
            import re

            require(
                k == "TIGER"
                and s["role"] == "network"
                and re.fullmatch(re.escape(TIGER) + r"tl_2025_\d{5}_roads.zip", s["url"])
            )
            require(
                q == dict(bbox=q["bbox"], classes=list(CLASSES))
                and len(q["bbox"]) == 4
                and all(abs(x - y) < 1e-7 for x, y in zip(q["bbox"], bounds))
            )
        require(set(s) == expected)
    require({"TIGER", "OSM winter tags"} <= {s["name"] for s in sources})


def validate(deck, data):
    require(
        set(data) == {"paths", "method", "free_before", "free_after", "scratch_bytes"}
        and data["method"] == METHOD
    )
    require(
        min(data["free_before"], data["free_after"]) >= 2 * 2**30
        and 0 <= data["scratch_bytes"] <= 200_000_000
    )
    rows = targets(deck)
    require([a.identity(r) for r in rows] == [v["representative"] for v in data["paths"]])
    for r, v in zip(rows, data["paths"]):
        require(
            set(v)
            == set(
                "representative sources segments destination boundary_gap_m length_m local_m unverified_m access_winter_status nearest_published_plowed_m sanding_path".split()
            )
        )
        p, bounds, fwd, _ = frame(r)
        check_sources(r, v["sources"], bounds)
        source = next((s for s in v["sources"] if s["role"] == "maintenance"), None)
        gap = v["boundary_gap_m"]
        require(gap >= 0 and abs(gap - r["road_m"]) < 1)
        for path in (v, v["sanding_path"]):
            if path is None:
                continue
            if path is not v:
                require(
                    set(path) == {"length_m", "segments"}
                    and any(s["name"] == "King sanding" and s["hits"] for s in v["sources"])
                )
            segments = path["segments"]
            previous = None
            for seg in segments:
                require(set(seg) == {"class", "source", "length_m", "line"} and seg["class"] in CLASSES)
                line = transform(fwd, sh.LineString(seg["line"]))
                require(line.is_valid and abs(line.length - seg["length_m"]) < 0.001 and line.length > 0)
                require(
                    abs(p.boundary.distance(sh.Point(line.coords[0])) - gap) < 0.001
                    if previous is None
                    else previous == seg["line"][0]
                )
                previous = seg["line"][-1]
                if seg["source"] is not None:
                    require(
                        (
                            source
                            and seg["source"] == source["name"]
                            and source["hits"]
                            and seg["class"] in CLASSES[:2]
                        )
                        if path is v
                        else seg["source"] == "King sanding"
                    )
            require(path["length_m"] == (sum(s["length_m"] for s in segments) if segments else None))
        main = v["segments"]
        require(v["destination"] in ("winter route", "highway", "disconnected"))
        require(
            v["local_m"] == (sum(s["length_m"] for s in main if s["class"] == "S1400") if main else None)
        )
        require(
            v["unverified_m"]
            == (gap + sum(s["length_m"] for s in main if not s["source"]) if main else None)
        )
        require(verdict(main, source, gap) == (v["access_winter_status"], v["nearest_published_plowed_m"]))
        require((v["destination"] == "winter route") == (v["nearest_published_plowed_m"] is not None))


def check(folder=OUT):
    for deck in (WEST, PNW):
        validate(deck, payload(product(deck), a.read(folder / deck / "winter_access.json")))


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        acquire()
        prefetch()
        run()
        publish()
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        raise SystemExit("Specify build or check")
