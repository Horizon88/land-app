"""Offline Run 144 dossier builder, using pinned public windows only."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr144")
from pathlib import Path
import json, math, pickle, hashlib, collections
from unittest.mock import patch
from functools import lru_cache
import snowrecon_otaru_r143 as u
from snowrecon_otaru_r143 import prior, prev, r, core, sh, T, np, lidar, belt, inp, read

D = Path.home() / ".cache/snowrecon/r144"
d = read(inp.OTARU_R143)
B = d["backup"]
dates = [x for x in B["rows"] if x["town"] == "伊達市"]
akas = [x for x in B["rows"] if x["town"] == "赤井川村"]
aka = next(x for x in akas if not x["stops"])


def geom(x):
    return sh.union_all(
        [sh.geometry.shape(B["lots"][i]["geometry"]) for i in x["lots"]]
    )


def hist(x):
    return x["history"][x["selected"]]


def town(x):
    return "01233" if x["town"] == "伊達市" else "01409"


def area(code):
    return (
        sh.union_all([geom(x) for x in dates + [aka] if town(x) == code])
        .envelope.buffer(0.017)
        .envelope
    )


def pins(code):
    pin = next(p for p in r.b.read(r.view.MOJ) if code + "-" in p["url"])
    file = r.v.CACHE / Path(pin["url"]).name
    assert file.stat().st_size == pin["bytes"] and r.view.digest(file) == pin["sha256"]
    return file, pin["sha256"]


def parcels(code):
    file, h = pins(code)
    path = T / ("parcels" + code)
    if not path.exists():
        mask = area(code)
        sh.prepare(mask)
        parts = {
            r.p.c.digest(g): (g, ref, h)
            for g, ref in r.b.whole_lots(r.v.fringe.stream(file))
            if mask.intersects(g)
        }
        path.write_bytes(pickle.dumps(parts))
    return pickle.loads(path.read_bytes())


def osm(code):
    path = T / ("ways" + code)
    if not path.exists():
        import osmium

        assert r.view.digest(u.OSM) == u.old["sources"]["hokkaido.pbf"]["sha256"]
        mask = area(code).buffer(0.02)
        sh.prepare(mask)
        center = mask.centroid
        out = []
        for w in (
            osmium.FileProcessor(u.OSM)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(
                osmium.filter.KeyFilter(
                    "highway",
                    "waterway",
                    "landuse",
                    "aerialway",
                    "piste:type",
                    "building",
                    "residential",
                )
            )
        ):
            if len(w.nodes) < 2:
                continue
            if (
                abs(w.nodes[0].lon - center.x) > 0.2
                or abs(w.nodes[0].lat - center.y) > 0.2
            ):
                continue
            line = sh.LineString([(p.lon, p.lat) for p in w.nodes])
            if mask.intersects(line):
                out.append(
                    (
                        w.id,
                        {
                            k: w.tags.get(k)
                            for k in [
                                "highway",
                                "access",
                                "surface",
                                "winter_service",
                                "waterway",
                                "aerialway",
                                "piste:type",
                                "landuse",
                                "residential",
                                "building",
                            ]
                        },
                        [n.ref for n in w.nodes],
                        line,
                        w.tags.get("highway") in r.b.routes.ROADS
                        and r.b.routes.eligible(w.tags),
                    )
                )
        path.write_bytes(pickle.dumps(out))
    return pickle.loads(path.read_bytes())


def tiles(code):
    west, south, east, north = area(code).bounds
    l, t = map(int, core.tile_xy(north, west, 16))
    rr, b = map(int, core.tile_xy(south, east, 16))
    keys = {f"16/{x}/{y}" for x in range(l, rr + 1) for y in range(t, b + 1)}
    if code == "01233":
        area_mask = area(code).buffer(0.023)
        for w, t, n, g, ok in osm(code):
            if ok:
                for lon, lat in g.coords:
                    if area_mask.covers(sh.Point(lon, lat)):
                        x, y = map(int, core.tile_xy(lat, lon, 16))
                        keys.add(f"16/{x}/{y}")
    return sorted(keys)


def roads(code):
    lines = []
    manifest = {}
    for k in tiles(code):
        key = k.replace("/", "-")
        p = (
            D / key
            if (D / key).exists()
            else r.b.routes.CACHE / "gsi_rdcl" / (k + ".geojson")
        )
        digest = r.view.digest(p)
        status = (
            read(D / (key + ".pin"))["status"]
            if p == D / key
            else (200 if p.stat().st_size else 404)
        )
        manifest[k] = [status, digest]
        if status != 200:
            continue
        for f in read(p)["features"]:
            if f["geometry"]["type"] == "LineString":
                tags = f["properties"]
                lines.append(
                    (
                        sh.geometry.shape(f["geometry"]),
                        tags["rdCtg"],
                        prev.scan.public_rdcl(tags),
                        k,
                    )
                )
    return lines, manifest


def trace(x, lines, ways):
    import heapq

    crs = core.local_crs(geom(x))

    def project(g):
        return core.to_metres(g, crs)

    base = hist(x)["point"]
    road = r.b.access(
        base, sh.STRtree([g for _, _, _, g, ok in ways if ok]), details=True
    )
    assert abs(road["distance_m"] - x["road_m"]) < 1e-6
    pt = road["point"]
    rdcl = [(g, t) for g, t, ok, key in lines]
    public = [g for g, t, ok, k in lines if ok]
    meta = [dict(tile=k, rdCtg=t) for g, t, ok, k in lines if ok]
    links = {}
    tree = sh.STRtree(public)
    tree.rdcl = dict(enumerate(meta))
    classes = sh.STRtree(project(np.array([g for g, t in rdcl])))
    pub = sh.STRtree(project(np.array(public)))
    graph = collections.defaultdict(list)
    coords = {}
    links = {}
    for w, t, nodes, line in (v[:4] for v in ways):
        if t["highway"] not in r.b.routes.ROADS or t["access"] in ("no", "private"):
            continue
        for j, (u, v) in enumerate(zip(nodes, nodes[1:])):
            a, b = line.coords[j : j + 2]
            coords[u] = a
            coords[v] = b
            dist = project(sh.LineString([a, b])).length
            for x, y in [(u, v), (v, u)]:
                graph[x].append((dist, y))
                links[x, y] = (w, t)

    start = min(coords, key=lambda k: math.dist(coords[k], pt))
    err = project(sh.Point(pt)).distance(project(sh.Point(coords[start])))
    assert err < 0.1, err
    heap = [(0, start, [])]
    seen = set()
    while heap:
        length, node, path = heapq.heappop(heap)
        if node in seen:
            continue
        seen.add(node)
        point = project(sh.Point(coords[node]))
        if not public:
            break
        index = int(pub.nearest(point))
        gap = point.distance(pub.geometries[index])
        if gap <= 10:
            break
        for step, other in graph[node]:
            if other not in seen:
                heapq.heappush(heap, (length + step, other, path + [(node, other)]))
    else:
        return dict(
            legs=[],
            endpoint=pt,
            nearest=r.b.access(base, tree, details=True),
            legal="legal access unverified",
            reason="no connected public match within 10 m",
        )
    if not public:
        return dict(
            legs=[],
            endpoint=pt,
            nearest=None,
            legal="legal access unverified",
            reason="no classified GSI road inside local tile window",
        )
    legs = []
    for u, v in path:
        wid, tags = links[u, v]
        line = project(sh.LineString([coords[u], coords[v]]))
        mid = line.interpolate(0.5, normalized=True)
        i = classes.nearest(mid)
        delta = mid.distance(classes.geometries[i])
        legs.append(
            dict(
                way=wid,
                **tags,
                geometry=[coords[u], coords[v]],
                m=line.length,
                gsi_m=delta,
                gsi=rdcl[i][1] if delta <= 10 else "unknown",
                winter="unknown",
                municipal="unknown",
            )
        )
    return dict(
        legs=legs,
        m=length,
        match_m=gap,
        public=meta[index],
        endpoint=pt,
        nearest=r.b.access(base, tree, details=True),
        legal="legal access unverified",
    )


def route(x):
    code = town(x)
    return trace(x, roads(code)[0], osm(code))


def paths(x):
    return {**x["paths"], "road": [hist(x)["point"], route(x)["endpoint"]]}


def envelope(x, rad=500):
    local = core.local_crs(geom(x))
    return core.from_metres(
        core.to_metres(
            sh.union_all([sh.LineString(p) for p in paths(x).values()]), local
        )
        .buffer(rad)
        .envelope,
        local,
    )


def ring(x, parts):
    g = geom(x)
    assert g.equals(sh.union_all([parts[i][0] for i in x["lots"]]))
    return prior.s.ring_of(
        dict(g=g, ring=[i for i in parts if i not in x["lots"]]), parts
    )


def catchment(group):
    crs = core.local_crs(geom(group[0]))
    rows = []
    for x in group:
        line = paths(x)
        buffer = core.from_metres(
            core.to_metres(
                sh.union_all([sh.LineString(v) for v in line.values()]), crs
            ).buffer(110),
            crs,
        )
        rows.append(
            dict(
                id=x["id"],
                paths=line,
                point=hist(x)["point"],
                lots=x["lots"],
                terrain=dict(surface=lidar.surface(buffer)[4]),
                above_lift=x["lift_exposure"],
                above_return=x["return_exposure"],
            )
        )
    with patch.multiple(u, rows=rows, crs=crs, old={"parcels": B["lots"]}):
        return u.avalanche()


def hazards(code):
    p = T / ("hazard" + code)
    if not p.exists():
        a = area(code)
        cuts = {}
        for tag in ["A30a5", "A3325"]:
            src = prior.D / (tag + ".zip")
            assert r.view.digest(src) == u.old["sources"][src.name]["sha256"]
            cuts[tag] = sh.union_all(
                [g.intersection(a) for g in prior.layer(src, a) if g.intersects(a)]
            )
        p.write_bytes(pickle.dumps(cuts))
    return pickle.loads(p.read_bytes())


def audit(code):
    pp = parcels(code)
    group = dates if code == "01233" else [aka]
    keys = set()
    for x in group:
        keys.update(x["lots"])
        keys.update(i for i, v in ring(x, pp).items() if v["gap_m"] <= 5)
    env, features = prior.s.layers()
    stats = r.p.describe({i: pp[i] for i in sorted(keys)}, features, env)
    for i, s in stats.items():
        for k in ("pin", "ref", "geometry"):
            s.pop(k)
        if not s["blocks"] and s["area_m"] > 0:
            s["kind"] = "sliver_review" if s["review"] else "clearable"
        g = pp[i][0]
        src = lidar.surface(g)
        z, tf, inside = lidar.resample(g, *src[:2], 3)
        v = z[inside & np.isfinite(z)]
        s.update(
            band=[float(v.min()), float(v.max())] if v.size else None,
            void=1 - src[2],
            surface=src[4],
            geometry=sh.geometry.mapping(g),
        )
    return stats


def strips(x, contacts):
    import re, fiona

    code = town(x)
    positive = [i for i, v in contacts.items() if 0 < v["gap_m"] <= 5]
    if not positive:
        return {}
    pp = parcels(code)
    crs = core.local_crs(geom(x))

    def project(g):
        return core.to_metres(g, crs)

    def geo(g):
        return sh.geometry.mapping(core.from_metres(g, crs))

    file, _ = pins(code)
    target = T / ("strips" + code)
    mask = area(code)
    if not target.exists():
        sh.prepare(mask)
        out = []
        for g, q in r.v.fringe.stream(file):
            if not mask.intersects(g):
                continue
            label = q["地番"]
            typ = (
                "water"
                if "水" in label
                else (
                    "road"
                    if "道" in label
                    else (
                        "number"
                        if re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", label)
                        else (
                            "composite"
                            if re.fullmatch(r"[0-9-]+X\([0-9]+/[0-9]+\)", label)
                            else (
                                "unnumbered"
                                if not label or "地番なし" in label
                                else "other"
                            )
                        )
                    )
                )
            )
            out.append((g, typ))
        target.write_bytes(pickle.dumps(out))
    pieces = pickle.loads(target.read_bytes())
    path = T / "W05.zip"
    if not path.exists():
        path.symlink_to(u.D / "rivers")
    assert r.view.digest(path) == d["sources"]["rivers"]["sha256"]
    with fiona.open(
        "zip://" + str(path) + "!W05-09_01-g_GML/W05-09_01-g_Stream.shp"
    ) as source:
        rivers = [
            sh.geometry.shape(f.geometry) for f in source.filter(bbox=mask.bounds)
        ]
    ways = osm(code)
    layers = {
        "W05": rivers,
        "GSI": [g for g, *_ in roads(code)[0]],
        "OSM road": [
            g for w, t, n, g, ok in ways if t["highway"] and t["highway"] != "track"
        ],
        "OSM track": [g for w, t, n, g, ok in ways if t["highway"] == "track"],
        "OSM water": [g for w, t, n, g, ok in ways if t["waterway"]],
    }
    strips = {}
    rows = [dict(id=x["id"], paths=paths(x))]
    for key in positive:
        site = project(geom(x))
        other = project(pp[key][0])
        link = contacts[key]
        gap = sh.shortest_line(site, other)
        w = site.distance(other)
        assert w == link["gap_m"]
        lens = site.buffer(w + 0.5).intersection(other.buffer(w + 0.5))
        local = core.from_metres(lens, crs)
        found = [(project(g), typ) for g, typ in pieces if local.intersects(g)]
        blank = lens.difference(sh.union_all([g for g, t in found if t == "number"]))
        mid = gap.interpolate(0.5, normalized=True)
        intervening = {
            i: project(g).intersection(gap).length
            for i, (g, _, _) in pp.items()
            if i not in x["lots"] + [key]
            and local.intersects(g)
            and project(g).intersection(gap).length > 0
        }
        # A third numbered parcel occupies the midpoint. Measure that throat instead
        # of silently moving the sample to a different unmapped sliver.
        mapped = not blank.covers(mid)
        sample = lens.difference(site.union(other)) if mapped else blank
        strip = min(sh.get_parts(sample), key=lambda g: g.distance(mid))
        assert strip.covers(mid)
        axis = np.diff(sh.get_coordinates(gap), axis=0)[0][::-1] * [1, -1] / w
        overlaps = {
            k: float(
                sum(
                    strip.intersection(project(g)).length
                    for g in arr
                    if g.intersects(local)
                )
            )
            for k, arr in layers.items()
        }
        xml = {
            t: strip.intersection(sh.union_all([g for g, y in found if y == t])).area
            for t in ["number", "road", "water", "unnumbered", "composite", "other"]
        }
        road = (
            any(overlaps[t] > 0 for t in ["GSI", "OSM road", "OSM track"])
            or xml["road"] > 0
        )
        water = overlaps["W05"] > 0 or overlaps["OSM water"] > 0 or xml["water"] > 0
        status = (
            "likely road"
            if road and not water
            else "likely waterway" if water and not road else "unknown"
        )
        strips[key] = dict(
            width=w,
            length=float(np.ptp(sh.get_coordinates(strip) @ axis)),
            area=strip.area,
            geometry=geo(strip),
            overlap_m=overlaps,
            xml_m2=xml,
            status="other" if mapped else status,
            intervening=intervening,
            unmapped_m2=strip.intersection(blank).area,
            legs={
                x["id"]: {
                    k: strip.intersection(project(sh.LineString(v))).length
                    for k, v in x["paths"].items()
                }
                for x in rows
            },
        )
    return strips


def controls():
    s = d["snow"]["sites"][u.rows[0]["id"]]
    assert (s["difference"]["median"], s["matched_lapse"]["median"]) == (
        232.2932451040333,
        136.39093975702414,
    )
    z = dates[0]
    assert z["id"].startswith("0dbbaa5f22b6")
    assert (
        hist(z)["depth"],
        hist(z)["median"],
        z["lift"]["length_m"],
        z["lift"]["gain_m"],
        z["road_m"],
        z["return_exposure"],
        z["lift_exposure"],
    ) == (
        171.23581359169881,
        181.82106108926004,
        320.0,
        139.08389134122882,
        980.3310139085881,
        1881,
        1620,
    )
    y = next(x for x in dates if x["id"].startswith("142aa46bd546"))["lift"]
    assert (round(y["length_m"], 2), round(y["gain_m"], 2)) == (322.82, 136.31)
    assert "330円" in (D / "fee2").read_text()
    assert prior.pins() == u.old["sources"]


def resorts():
    assert r.view.digest(prior.SKI) == prior.SKI.stem
    return [
        (f["properties"]["name"], sh.geometry.shape(f["geometry"]))
        for f in read(prior.SKI)["features"]
        if f["geometry"]
        and f["properties"].get("name")
        and f["properties"].get("status") == "operating"
        and sh.geometry.shape(f["geometry"]).intersects(
            sh.box(140.4, 42.4, 141.5, 43.5)
        )
    ]


def travel():
    folder = Path.home() / ".cache/snowrecon/story/access"
    prior.access.sources(folder)
    table = prior.access.build(
        folder,
        [
            (
                "p1-wholesite",
                [
                    [x["id"], None, None, sh.geometry.mapping(geom(x))]
                    for x in dates + [aka]
                ],
            )
        ],
    )
    for x in dates + [aka]:
        got = r.p.whole.getting_there(geom(x), table, x["id"])
        assert json.loads(json.dumps(got)) == x["travel"]


def rank(row):
    x = row["data"]
    return [
        row["questions"],
        x["road_m"],
        -hist(x)["median"],
        x["return_exposure"] + x["lift_exposure"],
        len(x["lots"]),
    ]


def dossier(code, group, areas):
    pp = parcels(code)
    stats = audit(code)
    crs = core.local_crs(geom(group[0]))

    def project(g):
        return core.to_metres(g, crs)

    ways = osm(code)
    lines, manifest = roads(code)
    hz = hazards(code)
    catch = catchment(group)
    ski = [(name, project(g)) for name, g in areas]
    structures = sh.union_all(
        [
            project(sh.make_valid(sh.Polygon(g)))
            for _, t, _, g, _ in ways
            if t["building"] not in (None, "no") and g.is_closed and len(g.coords) > 3
        ]
    )
    rd = sh.union_all([project(g) for _, t, _, g, ok in ways if ok])
    public = sh.union_all([project(g) for g, t, ok, k in lines if ok])
    for i, q in stats.items():
        piece = project(pp[i][0])
        q.update(
            road_gap_m=piece.distance(rd),
            public_gap_m=piece.distance(public),
            building_m2=piece.intersection(structures).area,
            nearest_ski=min((piece.distance(poly), name) for name, poly in ski),
        )
    rows = []
    for x in group:
        site = project(geom(x))
        assert all(
            stats[i]["kind"] == "clearable" and not B["lots"][i]["zones"]["hoan"]
            for i in x["lots"]
        )
        neighbours = ring(x, pp)
        assert set(neighbours) == set(x["ring"])
        for i, v in neighbours.items():
            if v["gap_m"] > 5:
                v["reason"] = "not adjoining"
            else:
                v["reason"] = "touching" if v["gap_m"] == 0 else "strip review"
                band = stats[i]["band"]
                v["roles"] = [
                    name
                    for name, xy in paths(x).items()
                    if sh.LineString(xy).intersects(pp[i][0])
                ]
                if not v["roles"]:
                    v["roles"] = ["unassigned neighbour"]
        a = trace(x, lines, ways)
        path = {**x["paths"], "road": [hist(x)["point"], a["endpoint"]]}
        cuts = {}
        crossings = {}
        for name, xy in path.items():
            way = project(sh.LineString(xy))
            cuts[name] = {k: way.intersection(project(z)).length for k, z in hz.items()}
            if name == "road" or name.startswith("cat"):
                hit = {
                    i: project(piece)
                    for i, (piece, _, _) in pp.items()
                    if piece.intersects(sh.LineString(xy).buffer(0.00001))
                }
                ext = {
                    i: way.intersection(piece).length
                    for i, piece in hit.items()
                    if i not in x["lots"] and way.intersection(piece).length > 0
                }
                crossings[name] = dict(
                    outside=ext,
                    unmapped_m=way.difference(sh.union_all(list(hit.values()))).length,
                )
        nearby = sorted(
            (site.distance(p), n)
            for n, p in ski
            if site.distance(p) <= 15000 or "ルスツ" in n or "中山峠" in n
        )
        assert abs(nearby[0][0] - x["ski_m"]) < 1e-5
        mapped = {
            k: sum(
                site.intersection(project(g)).length for w, t, n, g, ok in ways if t[k]
            )
            for k in ["aerialway", "piste:type"]
        }
        subdivision = [
            w
            for w, t, n, g, ok in ways
            if (t["residential"] or t["landuse"] == "residential")
            and site.intersects(
                project(sh.Polygon(g) if g.is_closed and len(g.coords) > 3 else g)
            )
        ]
        questions = (
            len(x["stops"])
            + sum(v > 0 for q in cuts.values() for v in q.values())
            + int(bool(subdivision))
        )
        assert (
            x["road_m"] <= 1000
            and not x["stops"]
            and not any(mapped.values())
            and not subdivision
        )
        rows.append(
            dict(
                data=x,
                questions=questions,
                hazards=cuts,
                access=a,
                dependencies=crossings,
                contacts=neighbours,
                strips=strips(x, neighbours),
                resorts=nearby,
                intersection_m=mapped,
                residential_ways=subdivision,
                margin=1000 - x["road_m"],
                outcome="Open (methods disagree)",
            )
        )
    rows.sort(key=lambda row: (rank(row), row["data"]["id"]))
    for row in rows:
        row["delta"] = [a - b for a, b in zip(rank(row), rank(rows[0]))]
    return dict(
        rows=rows,
        parcels=stats,
        archive=pins(code)[1],
        rdcl=manifest,
        terrain=catch,
        hazards={k: sh.geometry.mapping(v) for k, v in hz.items() if not v.is_empty},
    )


def land():
    controls()
    travel()
    ski = resorts()
    return {
        code: dossier(code, group, ski)
        for code, group in [("01233", dates), ("01409", [aka])]
    }


def plan(sites, write=False):
    import csv

    result = {}
    private = []
    for code, a in sites.items():
        pp = parcels(code)
        selected = a["rows"][:3]

        def ref(i):
            record = pp[i][1]
            return (selected[0]["data"]["town"], record["所在"], record["地番"])

        primary = set(map(ref, selected[0]["data"]["lots"]))
        site = {ref(i) for x in selected for i in x["data"]["lots"]}
        approach = {
            ref(i)
            for x in selected
            for v in x["dependencies"].values()
            for i in v["outside"]
        }
        result[code] = dict(
            primary=len(primary),
            selected=len(site),
            total=len(site | approach),
            yen=330 * len(site | approach),
        )
        for k in sorted(site | approach):
            private.append(
                [
                    *k,
                    (
                        "primary"
                        if k in primary
                        else "alternate" if k in site else "access"
                    ),
                ]
            )
    if write:
        path = Path.home() / "snowrecon_private/r144_plan.csv"
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as f:
            w = csv.writer(f)
            w.writerow(["市町村", "所在", "地番", "scope"])
            w.writerows(private)
    return result


def sources():
    records = {}
    for p in sorted(D.glob("*.pin")):
        q = read(p)
        if q["bytes"]:
            assert r.view.digest(p.with_suffix("")) == q["sha256"]
        records[p.stem] = q
    folder = D / "daily/2026-12-31"
    series = read(folder / "index.json")
    for tile in [series["index"], *series["tiles"]]:
        assert (
            r.view.digest(folder / tile["url"].split("/snow/")[-1].replace("/", "-"))
            == tile["sha256"]
        )
    return dict(pins=records, day1=series)


def build():
    import snowrecon_r144_melt as melt

    T.mkdir(exist_ok=True)
    with patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ), patch.object(lidar, "load", belt.load), patch(
        "socket.socket.connect", side_effect=RuntimeError("offline")
    ):
        controls()
        snow = melt.study()
        assert all(
            v["verdict"] == "methods disagree"
            for k, v in snow["points"].items()
            if "/" in k
        ), "Re-evaluate ranking and backup branch if snow resolves"
        regions = land()
        return dict(
            **sources(),
            snow=snow,
            regions=regions,
            lookup=plan(regions),
            screen=[
                dict(
                    id=x["id"],
                    km=x["km"],
                    view=x["view"],
                    median=hist(x)["median"],
                    p25=hist(x)["p25"],
                    short=x["short"],
                    stops=x["stops"],
                )
                for x in akas
            ],
            otaru=u.rows[0]["id"],
        )


if __name__ == "__main__":
    obj = build()
    Path(inp.R144).write_text(
        json.dumps(
            inp.stamped(inp.R144, obj),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )
