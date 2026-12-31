"""Run 143. All analysis reads local snapshots. No registry queries."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr143")
import json, re, pickle, hashlib, math, zipfile
from pathlib import Path
from unittest.mock import patch
import snowrecon_otaru_r142 as prior
from snowrecon_otaru_r142 import sh, core, np, r, lidar, belt, T, prev, OSM, inp
import snowrecon_snow_r141 as snow

D = Path.home() / ".cache/snowrecon/r143"
read = lambda path: json.loads(Path(path).read_bytes())
old = read(inp.OTARU_R142)
rows = old["rows"][:3]
base = sh.Point(rows[0]["point"])
crs = core.local_crs(base)


def project(g):
    return core.to_metres(g, crs)


def geo(g):
    return sh.geometry.mapping(core.from_metres(g, crs))


def ways():
    import osmium

    path = T / "ways"
    if not path.exists():
        assert r.view.digest(OSM) == old["sources"]["hokkaido.pbf"]["sha256"]
        area = base.buffer(0.04)
        out = []
        for w in (
            osmium.FileProcessor(OSM)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter("highway", "waterway"))
        ):
            if len(w.nodes) < 2:
                continue
            if abs(w.nodes[0].lon - base.x) > 0.1 or abs(w.nodes[0].lat - base.y) > 0.1:
                continue
            g = sh.LineString([(p.lon, p.lat) for p in w.nodes])
            if not area.intersects(g):
                continue
            out.append(
                (
                    w.id,
                    {
                        k: w.tags.get(k, "unknown")
                        for k in (
                            "highway",
                            "waterway",
                            "access",
                            "surface",
                            "winter_service",
                            "oneway",
                        )
                    },
                    [n.ref for n in w.nodes],
                    g,
                )
            )
        path.write_bytes(pickle.dumps(out))
    return pickle.loads(path.read_bytes())


def archive():
    pin = old["archive"]
    file = next(r.v.CACHE.glob("01203-*.zip"))
    assert file.stat().st_size == pin["bytes"] and r.view.digest(file) == pin["sha256"]
    target = T / "adjacent-v2"
    if not target.exists():
        area = base.buffer(0.014)
        sh.prepare(area)
        out = []
        for g, q in r.v.fringe.stream(file):
            if not area.intersects(g):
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
    return pickle.loads(target.read_bytes())


def pins():
    urls = dict(x.split() for x in (D / "log").read_text().splitlines())
    assert len(urls) == len((D / "log").read_text().splitlines()) <= 150
    return {
        k: dict(
            url=u,
            date="2026-12-31",
            sha256=r.view.digest(D / k) if (D / k).stat().st_size else None,
            bytes=(D / k).stat().st_size,
        )
        for k, u in sorted(urls.items())
    }


def table(key):
    html = (D / key).read_text()
    assert "最深積雪" in html
    for row in re.findall("<tr[^>]*>(.*?)</tr>", html, re.S):
        cols = re.findall("<td[^>]*>(.*?)</td>", row, re.S)
        if cols and re.search(r">\d+</a>", cols[0]):
            yield [re.sub("<[^>]*>", "", x).strip() for x in cols]


def summary(values):
    if not values:
        return dict(verdict="still open")
    med = float(np.median(list(values.values())))
    p10 = float(np.percentile(list(values.values()), 10))
    hits = sum(z >= 159.41 for z in values.values())
    return dict(
        n=len(values),
        median=med,
        p10=p10,
        hits=hits,
        share=hits / len(values),
        worst=sorted(values, key=lambda yr: (values[yr], yr))[:3],
        verdict=(
            "Below"
            if med < 159.41
            else "Confirmed" if hits * 2 >= len(values) else "Weak"
        ),
    )


def annual():
    raw = snow.observations()
    v = read(inp.SNOW_R141)
    loo = snow.validate(raw["stations"])
    best = loo["order"][0]
    assert (
        best == "G02-22 difference"
        and round(loo["stats"][best]["common"]["rmse"], 4) == 2.5733
    )
    assert r.view.digest(snow.C / "amedas") == raw["pins"]["amedas"]["sha256"]
    ids = {
        k
        for k, z in read(snow.C / "amedas").items()
        if z["elems"][5] == "1"
        and core.hav_km(
            rows[0]["point"][::-1], [z[t][0] + z[t][1] / 60 for t in ["lat", "lon"]]
        )
        <= 40
    }
    assert ids == set(v["sites"][rows[0]["id"]]["km"])
    st = {}
    for k in sorted(ids):
        s = raw["stations"][k]
        syn = "sfc" in raw["pins"]["normal" + k]["url"]
        years = {}
        daily = {}
        missing = {}
        for source in ["y" + k, "yr" + k]:
            if not (D / source).exists():
                continue
            for fields in table(source):
                yr = fields[0]
                val = fields[16 if syn else 10]
                if len(yr) != 4 or int(yr) > 2026:
                    continue
                if val.isdigit():
                    assert yr not in years or years[yr]["cm"] == int(val)
                    years.setdefault(yr, dict(cm=int(val), source=source))
                elif yr not in years:
                    missing[yr] = val
        if "2026" not in years:
            missing["2026"] = "No complete annual maximum on either page"
        for mo in [1, 2, 3, 12]:
            key = f"day{k}-{mo}"
            records = {}
            for f in table(key):
                idx = 17 if syn else 16
                records[f[0]] = [int(y) if y.isdigit() else y for y in f[idx : idx + 2]]
            daily[key] = records
        st[k] = dict(
            name=s["station"],
            alt=s["elevation"],
            mesh=s["G02-22"],
            years=years,
            missing=missing,
            daily=daily,
        )
    results = {}
    for x in rows:
        a = v["sites"][x["id"]]
        src = read(inp.FREE_BASE) if a["original"] else v["neighbours"]
        q = snow.evaluate(src["cards"][x["id"]], raw, loo)
        assert (
            q["frequency"] == a["frequency"]
            and q["methods"][best]["adjusted_cm"] == x["snow"]
        )
        if x == rows[0]:
            assert (
                x["snow"] == 232.61029189285605
                and (x["years"]["hits"], x["years"]["n"]) == (15, 103)
                and a["elevation"] == 134.96
            )
        assert set(a["km"]) <= ids
        ledger = {}
        for year in sorted({y for s in st.values() for y in s["years"]}):
            available = {
                k: dict(raw["stations"][k], cm=s["years"][year]["cm"])
                for k, s in st.items()
                if year in s["years"]
            }
            m = snow.estimate(a, available)["methods"].get(best)
            i = next((k for k in q["same"] if k in available), None)
            ledger[year] = dict(
                ids=m["ids"] if m else [],
                difference=m["adjusted_cm"] if m else None,
                nearest=i,
                lapse=(
                    available[i]["cm"]
                    + q["methods"]["same side"]["slope_cm_m"]
                    * (a["elevation"] - st[i]["alt"])
                    if i
                    else None
                ),
            )
        results[x["id"]] = dict(
            years=ledger,
            matched_lapse=summary(
                {
                    yr: y["lapse"]
                    for yr, y in ledger.items()
                    if y["difference"] is not None
                }
            ),
            base=a["elevation"],
            mesh=a["G02-22"],
            slope=q["methods"]["same side"]["slope_cm_m"],
            **{
                method: summary(
                    {yr: y[method] for yr, y in ledger.items() if y[method] != None}
                )
                for method in ["difference", "lapse"]
            },
        )
    return dict(stations=st, sites=results)


def roads():
    import heapq, collections
    import fiona

    area = sh.union_all(
        [sh.geometry.shape(x["geometry"]) for x in old["parcels"].values()]
    ).envelope
    allways = ways()
    rdcl = []
    public = []
    meta = []
    pins = {}
    for key, sha in old["rdcl"].items():
        f = (
            D / key.replace("/", "-")
            if sha == "not cached"
            else r.b.routes.CACHE / "gsi_rdcl" / (key + ".geojson")
        )
        h = r.view.digest(f) if f.stat().st_size else "404"
        assert sha in ("not cached", h)
        pins[key] = h
        if h == "404":
            continue
        for feature in read(f)["features"]:
            if feature["geometry"]["type"] != "LineString":
                continue
            line = sh.geometry.shape(feature["geometry"])
            tags = feature["properties"]
            rdcl.append((line, tags["rdCtg"]))
            if prev.scan.public_rdcl(tags):
                public.append(line)
                meta.append(
                    dict(
                        tile=key,
                        rdCtg=tags["rdCtg"],
                        rnkWidth=tags["rnkWidth"],
                        state=tags["state"],
                        sha256=h,
                    )
                )
    tree = sh.STRtree(public)
    tree.rdcl = dict(enumerate(meta))
    classes = sh.STRtree(project(np.array([g for g, t in rdcl])))
    pub = sh.STRtree(project(np.array(public)))
    graph = collections.defaultdict(list)
    coords = {}
    links = {}
    for w, t, nodes, line in allways:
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

    def trace(x):
        pt = x["access"]["point"]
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
            index = int(pub.nearest(point))
            gap = point.distance(pub.geometries[index])
            if gap <= 10:
                break
            for step, other in graph[node]:
                if other not in seen:
                    heapq.heappush(heap, (length + step, other, path + [(node, other)]))
        else:
            raise ValueError("no public match")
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
            nearest=r.b.access(x["point"], tree, details=True),
            legal="legal access unverified",
        )

    routes = {x["id"]: trace(x) for x in rows}
    assert rows[0]["road"] == 256.86534506392366
    assert (
        r.b.access(
            rows[0]["point"],
            sh.STRtree(
                [
                    g
                    for w, t, n, g in allways
                    if t["highway"] in r.b.routes.ROADS
                    and t["access"] not in ("private", "no")
                ]
            ),
            details=True,
        )["distance_m"]
        == rows[0]["road"]
    )
    path = T / "W05.zip"
    if not path.exists():
        path.symlink_to(D / "rivers")
    with fiona.open(
        "zip://" + str(path) + "!W05-09_01-g_GML/W05-09_01-g_Stream.shp"
    ) as src:
        assert src.bounds[0] > 100
        rivers = [sh.geometry.shape(x.geometry) for x in src.filter(bbox=area.bounds)]
    layers = {
        "GSI": [g for g, t in rdcl],
        "W05": rivers,
        "OSM road": [
            g for w, t, n, g in allways if t["highway"] not in ("unknown", "track")
        ],
        "OSM track": [g for w, t, n, g in allways if t["highway"] == "track"],
        "OSM water": [g for w, t, n, g in allways if t["waterway"] != "unknown"],
    }
    strips = {}
    pieces = archive()
    for key in old["strips"]:
        x = next(
            x
            for x in old["rows"]
            if key in x["neighbours"] and "strip" in x["neighbours"][key]
        )
        link = x["neighbours"][key]

        def part(i):
            return sh.geometry.shape(old["parcels"][i]["geometry"])

        site = project(sh.union_all([part(i) for i in x["lots"]]))
        other = project(part(key))
        gap = sh.shortest_line(site, other)
        w = site.distance(other)
        assert w == link["gap_m"]
        lens = site.buffer(w + 0.5).intersection(other.buffer(w + 0.5))
        local = core.from_metres(lens, crs)
        found = [(project(g), typ) for g, typ in pieces if local.intersects(g)]
        blank = lens.difference(sh.union_all([g for g, t in found if t == "number"]))
        mid = gap.interpolate(0.5, normalized=True)
        strip = min(sh.get_parts(blank), key=lambda g: g.distance(mid))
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
            status=status,
            legs={
                x["id"]: {
                    k: strip.intersection(project(sh.LineString(v))).length
                    for k, v in x["paths"].items()
                }
                for x in rows
            },
        )
    return dict(routes=routes, strips=strips, tiles=pins)


def flow(z):
    from scipy.sparse import csr_matrix

    grid = np.arange(z.size).reshape(z.shape)
    best = np.zeros_like(z)
    dest = np.full(z.shape, -1)
    for i in [-1, 0, 1]:
        for j in [-1, 0, 1]:
            if not i and not j:
                continue
            dy, dx = np.s_[
                max(0, -i) : z.shape[0] - max(0, i), max(0, -j) : z.shape[1] - max(0, j)
            ]
            v = grid[dy, dx] + i * z.shape[1] + j
            drop = (z[dy, dx] - z.ravel()[v]) / math.hypot(i, j)
            take = drop > best[dy, dx]
            best[dy, dx][take] = drop[take]
            dest[dy, dx][take] = v[take]
    mask = dest >= 0
    rev = csr_matrix(
        (np.ones(mask.sum(), dtype=np.uint8), (dest[mask], grid[mask])),
        shape=(z.size, z.size),
    )
    return dest.ravel(), rev


def upstream(target, z, slope, dest, rev):
    from scipy.ndimage import binary_dilation

    src = np.flatnonzero(target & np.isfinite(z))
    width = z.shape[1]
    distance = np.full(z.size, np.inf)
    distance[src] = 0
    end = np.full(z.size, -1)
    end[src] = src
    while src.size:
        starts = rev.indptr[src]
        ns = rev.indptr[src + 1] - starts
        group = np.repeat(starts - np.cumsum(ns) + ns, ns)
        cand = rev.indices[group + np.arange(len(group))]
        src = cand[end[cand] < 0]
        downstream = dest[src]
        end[src] = end[downstream]
        distance[src] = distance[downstream] + 3 * np.where(
            np.isin(abs(src - downstream), [1, width]), 1, math.sqrt(2)
        )
    catch = (end >= 0).reshape(z.shape)
    cells = np.flatnonzero(catch & (slope >= 30) & (slope <= 45))
    reach = cells[
        (distance[cells] > 0)
        & (
            z.ravel()[cells] - z.ravel()[end[cells]]
            >= math.tan(math.radians(20)) * distance[cells]
        )
    ]
    longest = max(reach, key=lambda i: distance[i], default=None)
    line = []
    if longest is not None:
        while True:
            line.append(longest)
            if distance[longest] == 0:
                break
            longest = dest[longest]
    return (
        dict(
            catchment_m2=int(catch.sum()) * 9,
            edge=bool(catch[[0, -1]].any() or catch[:, [0, -1]].any()),
            void_contact=bool(
                (binary_dilation(catch | target) & ~np.isfinite(z)).any()
            ),
            on_route_m2=int(sum(distance[cells] == 0)) * 9,
            release_m2=len(cells) * 9,
            max_slope=float(slope.ravel()[cells].max()) if len(cells) else None,
            reaches=bool(len(reach)),
            longest_m=float(distance[reach].max()) if len(reach) else None,
            lengths=distance[reach].tolist(),
        ),
        cells,
        line,
    )


def avalanche():
    import snowrecon_crb_sites as sites
    from rasterio.features import rasterize

    lines = {
        x["id"]: {
            **{k: project(sh.LineString(v)) for k, v in x["paths"].items()},
            "base": project(sh.Point(x["point"])),
        }
        for x in rows
    }
    for x in rows:
        area = core.from_metres(
            sh.union_all(list(lines[x["id"]].values())).buffer(110), crs
        )
        assert lidar.surface(area)[4] == x["terrain"]["surface"]
        g = sh.union_all(
            [sh.geometry.shape(old["parcels"][i]["geometry"]) for i in x["lots"]]
        )
        for k, field in [("return", "above_return"), ("lift", "above_lift")]:
            assert (
                sites.detail(g, dict(reference=dict(path=x["paths"][k], runout=[])))[
                    "above_m2"
                ]
                == x[field]
            )
    for rad in [500, 1000, 1600, 2200]:
        g = core.from_metres(
            sh.union_all([l for target in lines.values() for l in target.values()])
            .buffer(rad)
            .envelope,
            crs,
        )
        keys = sorted(r.keys(g, 17))
        missing = [
            k for k in keys if not r.path(k).exists() and not belt.tilefile(k).exists()
        ]
        if missing:
            raise FileNotFoundError(
                f"Offline DEM replay needs {len(missing)} additional cached tiles"
            )
        raw = lidar.surface(g)
        z, tf, inside = lidar.resample(g, *raw[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        dest, rev = flow(z)

        def coordinates(cells):
            if not len(cells):
                return []
            j, i = np.unravel_index(cells, z.shape)
            return (
                sh.get_coordinates(
                    core.from_metres(sh.points(*(tf * (i + 0.5, j + 0.5))), crs)
                )
                .round(8)
                .tolist()
            )

        out = {}
        for name, group in lines.items():
            out[name] = {}
            for k, line in group.items():
                target = rasterize(
                    [line], out_shape=z.shape, transform=tf, all_touched=True
                ).astype(bool)
                metrics, cells, path = upstream(target, z, slope, dest, rev)
                out[name][k] = dict(
                    **metrics, cells=coordinates(cells), path=coordinates(path)
                )
        edge = any(v["edge"] for x in out.values() for v in x.values())
        result = dict(
            buffer=rad,
            edge=edge,
            void_share=1 - raw[2],
            surface=raw[4],
            segments=out,
            tiles={
                "/".join(map(str, k)): r.view.digest(
                    belt.tilefile(k) if belt.tilefile(k).exists() else r.path(k)
                )
                for k in keys
            },
        )
        print("D8", rad, edge, 1 - raw[2], flush=True)
        if not edge:
            break
    return result


def pool():
    v = read(inp.SNOW_R141)
    free = read(inp.FREE_BASE)
    selected = {}
    for name, source in [("base", free), ("aka", v["aka"]), ("biei", v["biei"])]:
        for k, x in source["cards"].items():
            if name == "aka" or x["status"].startswith("conditional"):
                selected.setdefault(k, []).append((name, x))
    return selected


def land(area):
    path = T / "belt-land"
    if not path.exists():
        polys = {}
        A = r.b.japan.CACHE
        for name, suffix in [("A12 agriculture", "05.shp"), ("A12 farmland", "06.shp")]:
            polys[name] = list(prior.layer(A / "A12-15_01_GML.zip", area, suffix))
        for name in ["hoan", "kokuyu", "private_plan"]:
            polys[name] = prior.load_kind(
                A / "A13-15_01_GML.zip", name, area, simplify=False, windowed=True
            )
        for name, src, code in [
            ("A09", "A09", None),
            ("A29", "A29", None),
            ("A45", "A45shp", "SectionofUnit"),
        ]:
            polys[name] = list(prior.layer(prior.D / (src + ".zip"), area, code=code))
        out = {
            k: sh.union_all([g.intersection(area) for g in arr if area.intersects(g)])
            for k, arr in polys.items()
        }
        path.write_bytes(pickle.dumps(out))
    return pickle.loads(path.read_bytes())


def geometry():
    import snowrecon_pool_r141 as pool141
    import snowrecon_crb_station as station

    pool141.candidates(read(inp.SNOW_R141)["census"])
    parts = {**prev.parts_of(prev.source()), **station.database()}
    shapes = {k: prev.union(q[-1][1]["lots"], parts) for k, q in pool().items()}
    assert all(r.gid(g) == k for k, g in shapes.items())
    return parts, shapes


def buildings(area):
    import osmium

    path = T / "belt-buildings"
    assert r.view.digest(OSM) == old["sources"]["hokkaido.pbf"]["sha256"]
    if not path.exists():
        objs = []
        sh.prepare(area)
        for w in (
            osmium.FileProcessor(OSM)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter("building"))
        ):
            if not w.is_closed() or w.tags.get("building") == "no":
                continue
            p = w.nodes[0]
            if area.contains(sh.Point(p.lon, p.lat)):
                objs.append(
                    sh.make_valid(sh.Polygon([(p.lon, p.lat) for p in w.nodes]))
                )
        path.write_bytes(pickle.dumps(objs))
    return sh.STRtree(pickle.loads(path.read_bytes()))


def backups():
    import snowrecon_crb_station as station
    from collections import Counter

    parts, shapes = geometry()
    population = pool()
    area = sh.union_all([g.envelope.buffer(0.02) for g in shapes.values()])
    zones = land(area)
    structures = buildings(area)
    folder = Path.home() / ".cache/snowrecon/story/access"
    prior.access.sources(folder)
    table = prior.access.build(
        folder,
        [
            (
                "p1-wholesite",
                [[k, None, None, sh.geometry.mapping(g)] for k, g in shapes.items()],
            )
        ],
    )
    projections = [dict(shape=k, lots=q[-1][1]["lots"]) for k, q in population.items()]
    sight = station.view_rows(projections, parts)
    views = {x["shape"]: x["view"] for x in projections}
    raw = snow.observations()
    loo = snow.validate(raw["stations"])
    published = read(inp.SNOW_R141)
    for key, x in published["sites"].items():
        if x["town"] == "壮瞥町":
            z = snow.evaluate(read(inp.FREE_BASE)["cards"][key], raw, loo)
            assert z["verdict"] == "Below floor" and z["methods"] == x["methods"]
    date = next(t for k, t in population.items() if k.startswith("142aa46bd546"))[0][1][
        "lift"
    ]
    assert (round(date["length_m"], 2), round(date["gain_m"], 2)) == (322.82, 136.31)
    control = read(inp.TBAR_ROAD)["fit"]["site"]
    assert prev.snow(control)["evidence"]["adjusted_cm"] == 94.2628174423119
    ski = [
        (z["properties"], sh.geometry.shape(z["geometry"]))
        for z in read(prior.SKI)["features"]
        if z["geometry"]
        and z["properties"].get("name")
        and sh.geometry.shape(z["geometry"]).intersects(area.buffer(0.2))
    ]
    output = []
    lots = {}
    for k, records in population.items():
        history = {}
        for source, a in records:
            a["jma"] = prev.snow(a)
            result = snow.evaluate(a, raw, loo)
            history[source] = dict(
                status=a["status"],
                needs=a["needs"],
                stops=a["stops"],
                point=a["station"]["point"],
                mesh=result["G02-22"],
                depth=result["methods"][loo["order"][0]]["adjusted_cm"],
                lower=result["lower"],
                verdict=result["verdict"],
                years=result["frequency"],
                stations=result["same"][:3],
                base_m=result["elevation"],
                median=a["station"]["median"],
                p25=a["station"]["p25"],
            )
        assert len({z["verdict"] for z in history.values()}) == 1
        g = shapes[k]
        local = core.local_crs(g)

        def metric(geom):
            return core.to_metres(geom, local)

        site = metric(g)
        travel = r.p.whole.getting_there(g, table, k)
        q = dict(
            id=k,
            area=a["area_m2"],
            town=a["town"],
            km=a["km"],
            view=views[k],
            history=history,
            selected=source,
            verdict=result["verdict"],
            travel=travel,
            lots=a["lots"],
            lift=a["lift"],
            road_m=a["station"]["road_m"],
            votes=a["station"]["votes"],
            short=a["station"]["short_m"],
        )
        if result["verdict"] == "Supported":
            assert a["needs"] == ["mesh_src=G02-22"]
            assert not any(town == a["town"] for _, town in r.b.japan.LISTED)
            candidates = [
                i
                for i, (p, _, _) in parts.items()
                if i not in a["lots"] and g.buffer(0.00045).intersects(p)
            ]
            ring = station.ring_of(dict(g=g, ring=sorted(candidates)), parts)
            assert set(ring) == set(a["ring"]), (k, len(ring), len(a["ring"]))
            for i in a["lots"]:
                if i not in lots:
                    p = metric(parts[i][0])
                    assert area.covers(parts[i][0])
                    lots[i] = dict(
                        geometry=sh.geometry.mapping(parts[i][0]),
                        zones={
                            name: p.intersection(metric(poly)).area
                            for name, poly in zones.items()
                        },
                        building_m2=sh.union_all(
                            [
                                metric(structures.geometries[j])
                                for j in structures.query(parts[i][0])
                            ]
                        )
                        .intersection(p)
                        .area,
                    )
            density = {}
            for label, region in [
                ("site", site),
                ("outer500", site.buffer(500).difference(site)),
            ]:
                bs = [
                    metric(structures.geometries[i])
                    for i in structures.query(
                        core.from_metres(region, local), predicate="intersects"
                    )
                ]
                density[label] = dict(
                    count=len(bs),
                    per_ha=10000 * len(bs) / region.area,
                    m2=region.intersection(sh.union_all(bs)).area,
                )
            nearest = min(
                [
                    (site.distance(metric(poly)), y["name"], y.get("status", "unknown"))
                    for y, poly in ski
                ]
            )
            blocked = list(a["stops"])
            if any(lots[i]["zones"]["hoan"] > 0 for i in a["lots"]):
                blocked.append("hoan")
            if any(
                lots[i]["zones"]["kokuyu"] > 0
                or lots[i]["zones"]["A45"] > 0
                or lots[i]["zones"]["A12 farmland"] > 0
                for i in a["lots"]
            ):
                blocked.append("land review")
            if density["site"]["m2"]:
                blocked.append("mapped buildings")
            if (
                not a["ski_m"]
                or a["piste_contact"]
                or a["ski_overlap_m2"]
                or nearest[0] == 0
            ):
                blocked.append("not a lead: resort or club land")
            terrain = a["terrain"]
            src = read(inp.FREE_BASE) if source == "base" else published[source]
            q.update(
                status="evidence-supported; held by live G02-22 policy",
                notice="held by G02-22, rule-10 registry check pending",
                stops=blocked,
                roles=a["roles"],
                ring=ring,
                building=density,
                resort=nearest,
                ski_m=a["ski_m"],
                piste_m=a["piste_m"],
                overlap_m2=a["ski_overlap_m2"],
                piste_contact=a["piste_contact"],
                steep=terrain["steep_pct"],
                longest=terrain["longest_16_m"],
                return_exposure=terrain["above_m2"],
                lift_exposure=a["above_lift_m2"],
                sustained=terrain["touches_sustained"],
                paths=prior.routes(
                    dict(lift=a["lift"]["line"], reference=a["station"]["reference"]),
                    src,
                    a,
                ),
            )
        output.append(q)

    def rank(q):
        view = q["view"]
        return (
            "not a lead: resort or club land" in q.get("stops", []),
            min(q["km"].values()),
            -len(view["clear"]),
            -max(
                (m for m in (view["margins"] or {}).values() if m != None),
                default=-math.inf,
            ),
            q["id"],
        )

    output.sort(key=rank)
    assert any(
        q["verdict"] == "Supported" and min(q["km"].values()) <= 40 for q in output
    )
    return dict(rows=output, lots=lots, ray_pins=sight)


def build():
    from functools import lru_cache

    T.mkdir(parents=True, exist_ok=True)
    belt.guard()
    assert prior.pins() == old["sources"]
    assert "330円" in (D / "fees").read_text()
    with patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ), patch.object(lidar, "load", belt.load), patch(
        "socket.getaddrinfo", side_effect=RuntimeError("offline")
    ):
        weather = annual()
        access = roads()
        terrain = avalanche()
        other = backups()
    return dict(
        sources=pins(), snow=weather, access=access, terrain=terrain, backup=other
    )


if __name__ == "__main__":
    product = inp.OTARU_R143
    Path(product).write_text(
        json.dumps(
            inp.stamped(product, build()),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )
