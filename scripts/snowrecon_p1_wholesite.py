"""Run 133. A separate, evidence-only census of the pinned P1 worklist."""

import argparse, csv, hashlib, io, json, os, pickle, re, shutil, socket, subprocess
from collections import Counter, defaultdict
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
import numpy as np
import shapely as sh
import snowrecon_hb035_tomamu as tom
import snowrecon_yubari_ring as whole
import snowrecon_snowline as climate
from snowrecon_verified_fringe import (
    b,
    c,
    core,
    inputs,
    lidar,
    bst,
    require,
    ROOT,
    view,
    native,
    mid,
)

v = tom.v
TMP = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr133"))
PIN = "e51d318330bde08020b9787d26551b7ed276a795"
REPORT = ROOT / "docs/snowrecon_p1_wholesite.json"
CSV = ROOT / "data/snowrecon_p1_wholesite.csv"
NOTICE = "proposed update to the #392 worklist, not applied"


def space():
    require(shutil.disk_usage("/").free > 5 * 1024**3, "5 GiB floor")
    require(
        sum(p.stat().st_size for p in TMP.rglob("*") if p.is_file()) < 1.5 * 1024**3,
        "scratch limit",
    )


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source(p):
    return subprocess.check_output(
        ["git", "show", PIN + ":" + p],
        cwd=ROOT,
        env=dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1"),
    )


def seeds():
    raw = source("docs/snowrecon_registry_worklist.json")
    csvraw = source("data/snowrecon_registry_worklist.csv")
    d = json.loads(raw)
    ids = dict.fromkeys(
        r["best"]
        for r in csv.DictReader(io.StringIO(csvraw.decode()))
        if r["priority"] == "P1" and r["best"] != "HB-035"
    )
    require(
        list(ids)
        == list(
            dict.fromkeys(
                l["best"]
                for l in d["lots"].values()
                if l["priority"] == "P1" and l["best"] != "HB-035"
            )
        ),
        "worklist",
    )
    return (
        {k: d["sites"][k] for k in ids},
        d["lots"],
        dict(commit=PIN, json=sha(raw), csv=sha(csvraw)),
    )


def osm():
    import osmium

    p = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    pin = b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    require(view.digest(p) == pin, "OSM")
    out = {"area": [], "lift": []}
    for way in (
        osmium.FileProcessor(p)
        .with_locations()
        .with_filter(osmium.filter.KeyFilter("aerialway", "landuse"))
    ):
        if not way.is_way() or way.tags.get("abandoned") == "yes":
            continue
        if way.tags.get("landuse") == "winter_sports" and way.is_closed():
            kind = "area"
        elif way.tags.get("aerialway") in (
            "chair_lift",
            "gondola",
            "magic_carpet",
            "drag_lift",
            "cable_car",
            "t-bar",
            "platter",
            "rope_tow",
            "j-bar",
        ):
            kind = "lift"
        else:
            continue
        pts = [(n.lon, n.lat) for n in way.nodes]
        g = sh.make_valid(sh.Polygon(pts)) if kind == "area" else sh.LineString(pts)
        out[kind].append((way.id, g))
    return out, pin


def rings(base, geoms, links):
    distances = sh.distance(geoms, base)
    hit = distances <= 300
    for line in links:
        hit |= sh.intersects(geoms, line)
    return [
        (int(i), 1 if distances[i] <= 30 else 2, float(distances[i]))
        for i in np.flatnonzero(hit)
    ]


def census():
    sites, lots, book = seeds()
    features, pin = osm()
    sources = {}
    towns = defaultdict(list)
    for ident, r in sites.items():
        g = sh.union_all([sh.geometry.shape(lots[k]["geometry"]) for k in r["lots"]])
        crs = core.local_crs(g)
        base = core.to_metres(g, crs)
        links = []
        r["osm"] = {}
        for kind, items in features.items():
            dist, w, h = min(
                (base.distance(core.to_metres(h, crs)), w, h) for w, h in items
            )
            r["osm"][kind] = dict(way=w, m=dist, geometry=sh.geometry.mapping(h))
            if dist:
                links.append(sh.shortest_line(base, core.to_metres(h, crs)))
        towns[r["town"]].append((ident, crs, base, links))
    codes = defaultdict(set)
    for f in b.scan.boundaries():
        p = f["properties"]
        town = p["N03_004"]
        if town in towns:
            codes[town].add(p["N03_007"])
    pins = {Path(r["url"]).name[:5]: r for r in b.read(view.MOJ)}
    pieces = {}
    for town, jobs in towns.items():
        space()
        found = defaultdict(dict)
        errors = []
        for code in sorted(codes[town]):
            pinrow = pins.get(code)
            if not pinrow:
                errors.append(code + " no pin")
                continue
            path = v.CACHE / Path(pinrow["url"]).name
            if not path.exists() or view.digest(path) != pinrow["sha256"]:
                errors.append(code + " missing or hash mismatch")
                continue
            items = list(b.whole_lots(v.fringe.stream(path)))
            sources[code] = dict(pinrow, town=town, count=len(items))
            print(code, town, len(items), flush=True)
            if not items:
                continue
            geoms = np.array([x[0] for x in items])
            tree = sh.STRtree(geoms)
            for ident, crs, base, links in jobs:
                window = core.from_metres(
                    sh.union_all([base, *links]).envelope.buffer(310), crs
                )
                ix = tree.query(window)
                local = sh.transform(
                    geoms[ix],
                    lambda xy: np.column_stack(
                        core.transformer(4326, crs)(xy[:, 0], xy[:, 1])
                    ),
                )
                for i, ring, dist in rings(base, local, links):
                    g, ref = items[ix[i]]
                    k = c.digest(g)
                    pieces[k] = (g, ref, pinrow["sha256"])
                    found[ident][k] = [0 if k in sites[ident]["lots"] else ring, dist]
        for ident, *_ in jobs:
            s = sites[ident]
            s["ring"] = dict(sorted(found[ident].items()))
            missing = set(s["lots"]) - s["ring"].keys()
            s["pending"] = errors + ["unmatched " + k for k in sorted(missing)]
            s["status"] = "ring_pending_day1" if s["pending"] else "census"
        print(town, len(pieces), flush=True)
    return sites, pieces, features, dict(book=book, osm=pin, archives=sources)


def stage(key, func):
    space()
    p = TMP / key
    if p.exists():
        return pickle.loads(p.read_bytes())
    result = func()
    p.write_bytes(pickle.dumps(result))
    space()
    return result


def layers():
    sites, _, _ = seeds()
    with patch.object(
        v, "TOWNS", sorted({s["town"] for s in sites.values()})
    ), view.guard():
        return v.layers()


def measure(job):
    g, base, pins = job
    r = tom.measure(job)
    if r.get("low"):

        def load(x, y, z):
            return v.read(*pins[f"{z}/{x}/{y}"])

        r["base_m"] = core.elev_at(
            *r["low"], loader=lambda z, x, y: load(x, y, z), zoom=17
        )
    return r


def baseline():
    from concurrent.futures import ProcessPoolExecutor

    sites, lots, _ = seeds()
    tasks = {}
    for i, r in sites.items():
        g = sh.union_all([sh.geometry.shape(lots[k]["geometry"]) for k in r["lots"]])
        tasks[i] = (
            g,
            g,
            {
                k: (view.native_path(k), view.digest(view.native_path(k)))
                for k in view.keys(g)
            },
        )
    with ProcessPoolExecutor(3) as pool:
        for ident, result in zip(tasks, pool.map(measure, tasks.values())):
            print(ident, result.get("base_m"), result["stops"], flush=True)
            (TMP / ("seed-" + ident)).write_bytes(pickle.dumps(result))


def allowed(url):
    # All station records in this run are locally cached.
    require(
        re.fullmatch(re.escape(native.PREFIX) + r"17/\d+/\d+\.png", url),
        "network denied",
    )


@contextmanager
def guard():
    with patch.object(view, "allowed", allowed), view.guard(), patch.object(
        socket.socket, "connect_ex", side_effect=ValueError("network denied")
    ), patch.object(socket.socket, "sendto", side_effect=ValueError("network denied")):
        yield


def station_choice(point, z, table):
    candidates = sorted(
        (
            core.hav_km(point[::-1], [r[k][0] + r[k][1] / 60 for k in ("lat", "lon")]),
            key,
            r["alt"] - z,
        )
        for key, r in table.items()
        if r["elems"][5] == "1"
    )
    near = next((r for r in candidates if abs(r[2]) <= 150), None)
    return [
        (k, dist, dz, (dist, k, dz) == near)
        for dist, k, dz in dict.fromkeys(candidates[:2] + ([near] if near else []))
    ]


def disagree(mesh, normal):
    if mesh is None or normal is None:
        return None
    return abs(mesh - normal) > 50 or abs(mesh - normal) > normal * 0.5


def normals(sites, baseline_rows):
    from snowrecon_opportunity import depths

    pins = {}

    def page(key, url):
        raw = (climate.CACHE / key).read_bytes()
        pins[key] = dict(url=url, sha256=sha(raw))
        return raw.decode()

    table = json.loads(
        page("amedas", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json")
    )
    codes = {i: climate.mesh_code(*r["low"][::-1]) for i, r in baseline_rows.items()}
    meshes = {
        src: depths(set(codes.values()), False, source=src)
        for src in ("G02-12", "G02-22")
    }

    @lru_cache(None)
    def station(k):
        st = table[k]
        pref = page(
            "pref" + k[:2], climate.JMA + "select/prefecture.php?prec_no=" + k[:2]
        )
        for spec in re.findall(r"viewPoint\('([^)]*)'\)", pref):
            kind, block, label, _, d, m, e, n, *_ = spec.split("','")
            if (
                label != st["kjName"]
                or [int(d), float(m)] != st["lat"]
                or [int(e), float(n)] != st["lon"]
            ):
                continue
            source = "amd" if kind == "a" else "sfc"
            url = (
                climate.JMA
                + f"view/nml_{source}_ym.php?prec_no={k[:2]}&block_no={block}&year=&month=&day=&view=a4"
            )
            html = page("normal" + k, url)

            def cells(text):
                row = re.search(f'<th scope="row">{text}</th>(.*?)</tr>', html, re.S)
                return re.findall("<td[^>]*>(.*?)</td>", row[1])

            annual = cells("年")
            period = cells("統計期間")
            require(
                "最深積雪" in html
                and len(period) == len(annual) == (14 if kind == "a" else 17),
                "JMA format",
            )
            index = 8 if kind == "a" else 9
            years = "–".join(re.findall(r"\d{4}", period[index]))
            return dict(
                id=k,
                station=label,
                elevation=st["alt"],
                period=years,
                cm=int(annual[index]),
                source="normal" + k,
            )
        raise ValueError("unresolved station " + k)

    for ident, s in sites.items():
        base = baseline_rows[ident]
        z = base["base_m"]
        obs = [
            dict(station(k), km=km, delta_m=dz, elevation_match=match)
            for k, km, dz, match in station_choice(base["low"], z, table)
        ]
        mesh = {k: v[codes[ident]] for k, v in meshes.items()}
        normal = next(
            (
                r["cm"]
                for r in obs
                if r["elevation_match"] and r["period"] == "1991–2020"
            ),
            None,
        )
        s["snow"] = dict(
            mesh=mesh,
            code=codes[ident],
            stations=obs,
            mesh_station_disagree=disagree(mesh["G02-22"], normal),
        )
    return pins


class Capacity:
    def __init__(self):
        cap = tom.cap
        self.model = model = Path(os.environ["SNOWRECON_MODEL"]).resolve()
        config = b.read(inputs.CAPACITY_SOURCES)
        require(
            all(view.digest(model / k) == pin for k, pin in config["model"].items()),
            "V2 drift",
        )
        self.manifest = dict(model=config["model"], series={}, tiles={})
        self.table = json.loads((model / "cache/jma").read_bytes())
        self.regions = {
            k: cap.rank.AREAS.get(k, "") + " " + " ".join(vs)
            for k, vs in config["station_groups"].items()
        }
        self.read = cap.cached_tile(model, self.manifest["tiles"])
        self.folder = TMP / "weather"
        self.folder.mkdir(exist_ok=True)
        with cap.rank.model_directory(model), patch.object(
            sh, "transform", tom.fu.model_transform(sh.transform)
        ):
            import terrain, score, storms

            require(
                cap.rank.benchmark(terrain, model)["passed"]
                and all(score.cfg[k] == v for k, v in cap.rank.ASSUMPTIONS.items()),
                "V2 benchmark",
            )
        self.terrain, self.score, self.storms = terrain, score, storms

    @lru_cache(None)
    def weather(self, k):
        with patch.object(self.storms, "C", self.folder):
            obs, h = tom.cap.weather(k, self.model, self.folder, self.storms)
        self.manifest["series"][k] = h
        return obs

    def __call__(self, town, g):
        with patch.dict(tom.cap.rank.AREAS, self.regions):
            _, k = tom.cap.rank.nearest(town, g.centroid, self.table)
        if not k:
            return dict(days=None, reason="no station within 30 km")
        with tom.cap.rank.model_directory(self.model), patch.object(
            sh, "transform", tom.fu.model_transform(sh.transform)
        ):
            weather = self.weather(k)
            days = tom.cap.capacity(g, self.terrain, self.score, weather, self.read)
        return dict(
            days=days,
            station=k,
            storm_days=weather.get("mean_days"),
            reason=(
                None if days is not None else "V2 coverage or observations insufficient"
            ),
        )


def kind(info):
    if info["area_m"] == 0 or "ski" in info["blocks"]:
        return "ski interface"
    if "kokuyu" in info["overlaps"]:
        return "national forest"
    if set(info["blocks"]) - {"hoan"}:
        return "blocked"
    if "hoan" in info["overlaps"]:
        return "ski-through only"
    return "sliver_review" if info["review"] else "clearable"


def describe(pieces, features, env):
    @lru_cache(None)
    def trees(crs):
        return {
            t: sh.STRtree(core.to_metres(np.array([g for w, g in rows]), crs))
            for t, rows in features.items()
        }

    result = {}
    for i, (k, (g, ref, pin)) in enumerate(pieces.items()):
        if i % 500 == 0:
            space()
            print("interfaces", i, len(pieces), flush=True)
        info = v.describe(g, env)
        crs = core.local_crs(g)
        m = core.to_metres(g, crs)
        info.update(
            ref=ref,
            pin=pin,
            geometry=sh.geometry.mapping(g.simplify(0.000002, preserve_topology=True)),
        )
        for t, tree in trees(crs).items():
            j = int(tree.nearest(m))
            info[t + "_m"] = m.distance(tree.geometries[j])
            info[t + "_way"] = features[t][j][0]
            if t == "area" and not info[t + "_m"]:
                cut = sh.union_all(
                    [
                        m.intersection(tree.geometries[h])
                        for h in tree.query(m, predicate="intersects")
                    ]
                )
                info["overlaps"]["winter_sports"] = [
                    cut.area,
                    100 * cut.area / info["area"],
                    v.width(cut),
                ]
        info["kind"] = kind(info)
        result[k] = info
    return result


def register(sites, pieces):
    import snowrecon_day1 as day
    import snowrecon_forest_review as fr

    regions = day.regions()
    out = {}
    sources = {}
    for s in sites.values():
        for k in s["ring"]:
            out[k] = dict(region=regions[s["town"]], status="register_pending_day1")
    for code, (region, epsg) in tom.forest.ZONES.items():
        space()
        path = tom.forest.WORK / (code + ".zip")
        require(view.digest(path) == inputs.MINYURIN_SOURCES[code][1], "register")
        sources[region] = view.digest(path)
        group = {k: pieces[k][0] for k, x in out.items() if x["region"] == region}
        print("register", region, len(group), flush=True)
        with patch.object(day, "SCRATCH", TMP), patch.object(whole, "width", v.width):
            for k, stats in day.forest_overlay(path, group).items():
                fr.augment(stats)
                out[k].update(
                    {
                        f: stats[f]
                        for f in (
                            "status",
                            "differences",
                            "protected_m2",
                            "covered_m2",
                            "a13_m2",
                        )
                    }
                )
    return out, sources


def blocks(s, parts, records, strips):
    eligible = [
        k
        for k in s["ring"]
        if records[k]["kind"] in ("clearable", "ski-through only", "sliver_review")
    ]
    links = defaultdict(set)
    for i, j in b.graph([parts[k][0] for k in eligible], strips):
        a, z = eligible[i], eligible[j]
        links[a].add(z)
        links[z].add(a)
    # Smaller configurations must be connected subsets of the existing site.
    # Grow the original site as a unit, with every connected extension up to five lots.
    seed = tuple(sorted(s["lots"]))
    layer = {(k,) for k in seed if k in eligible}
    for n in range(1, 6):
        if not layer:
            break
        yield from sorted(layer)
        layer = {
            tuple(sorted((*row, k)))
            for row in layer
            for i in row
            for k in links[i]
            if k not in row and (n >= len(seed) or k in seed)
        }


def survey():
    s, p, f, m = stage("census", census)
    env = stage("env", layers)
    with guard(), patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        rec = stage("records", lambda: describe(p, f, env))
        print(Counter(r["kind"] for r in rec.values()))
        groups = {}
        for i, r in s.items():
            rows = list(blocks(r, p, rec, env[0][-1]))
            print(i[:12], len(r["ring"]), len(rows), r["pending"], flush=True)
            groups[i] = rows
        return groups


class Tiles:
    def __init__(self, limit):
        require(0 <= limit <= 5000, "DEM cap")
        self.limit = limit
        self.verified = {}
        self.requested = {}
        self.missing = set()
        self.load = lru_cache(480)(self._load)

    def path(self, k):
        cached = view.native_path(k)
        if cached.exists() and cached.stat().st_size:
            return cached
        return TMP / (k.replace("/", "-") + ".png")

    def reserve(self, keys, count=0):
        self.missing.clear()
        for x, y in sorted(keys):
            k = f"17/{x}/{y}"
            if k in self.verified:
                continue
            p = self.path(k)
            if (
                p.parent == TMP
                and k not in self.requested
                and len(self.requested) < self.limit
            ):
                space()
                if not p.exists():
                    require(
                        sum(1 for _ in TMP.glob("17-*.png")) < self.limit,
                        "aggregate tile cap",
                    )
                    try:
                        raw = native.fetch(k)
                    except RuntimeError:
                        raw = None
                    p.write_bytes(raw or b"")
                self.requested[k] = (
                    view.digest(p) if p.stat().st_size else "unavailable"
                )
            if p.exists() and p.stat().st_size:
                self.verified[k] = view.digest(p)
            else:
                self.missing.add(k)
        return not self.missing

    def _load(self, x, y, z, layer="dem1a_png"):
        k = f"{z}/{x}/{y}"
        require(
            z == 17 and layer == "dem1a_png" and k in self.verified, "unreserved " + k
        )
        return v.read(self.path(k), self.verified[k])

    def job(self, g, base):
        if self.reserve(c.tiles(g)):
            return g, base, {k: (self.path(k), self.verified[k]) for k in view.keys(g)}


def relief(g, tiles):
    keys = c.tiles(g)
    if len(keys) > 512 or not tiles.reserve(keys):
        return dict(
            dem="dem1a_pending",
            tile_count=len(keys),
            reason="large envelope" if len(keys) > 512 else "missing tiles",
        )
    raw, _, ratio, delta, pin, inside, _ = lidar.surface(g, masks=True)
    r = dict(
        coverage=ratio,
        relief_m=delta,
        dem="complete" if ratio == 1 else "incomplete",
        dem_sha256=pin,
    )
    if ratio == 1:
        heights = raw[inside]
        r.update(low_m=float(heights.min()), high_m=float(heights.max()))
    return r


def delta(r, old):
    if not all(
        k in x for x in (r, old) for k in ("mode", "path_length_m", "path_drop_m")
    ):
        return {}

    def path(x):
        if x["mode"] == "graded":
            return (x.get("graded_5m_track_length_m"), x["graded_5m"])
        return (x["path_length_m"], x["path_drop_m"])

    def diff(a, b):
        return a - b if a is not None and b is not None else None

    length, drop = path(r)
    before, prev = path(old)
    return dict(
        vertical_m=diff(r["relief_1a"], old["relief_1a"]),
        length_m=diff(length, before),
        drop_m=diff(drop, prev),
        days=diff(r.get("capacity", {}).get("days"), old["capacity"]["days"]),
        views=sorted(
            set(r.get("view", {}).get("clear", [])) - set(old["view"]["clear"])
        ),
    )


def switches(needs):
    return {
        dict(graded="return_graded", Kamikawa="Kamikawa v2").get(n, n) for n in needs
    }


def improvement(r, s):
    d = r["delta"]
    if r["stops"]:
        return False
    old = switches(s["needs"])
    new = switches(r["needs"])
    if not d or not new <= old:
        return False
    gain = any(
        (d[k] or 0) > 0 for k in ("vertical_m", "length_m", "drop_m", "days")
    ) or bool(d["views"])
    equal = all(d[k] == 0 for k in ("vertical_m", "length_m", "drop_m"))
    return gain or (equal and (new < old or len(r["lots"]) < s["lot_count"]))


def mesh_rows(codes):
    from snowrecon_opportunity import depths

    fits = b.read("data/snowrecon_snowline.json")
    values = {
        src: depths(set(codes), False, source=src) for src in ("G02-12", "G02-22")
    }

    def snow(town, point):
        code = climate.mesh_code(*point[::-1])
        out = dict(code=code)
        region = "Kamikawa" if town == "美瑛町" else "Shiribeshi"
        for src, m in values.items():
            cm = m.get(code)
            fit = fits[climate.region_key(src)][region]
            out[src] = dict(cm=cm)
            for ver, (_, threshold, se) in climate.floor_fields(fit).items():
                verdict = (
                    climate.verdict(cm, threshold, se) if cm is not None else "unknown"
                )
                if ver == "v2" and region != "Kamikawa":
                    verdict = "not applicable"
                out[src][ver] = dict(verdict=verdict, required_cm=threshold + se)
        return out

    return snow


def lot_surfaces(s, p, tiles):
    order = sorted({(n, k) for r in s.values() for k, (n, d) in r["ring"].items()})
    out = {}
    with patch.object(lidar, "load", tiles.load):
        for n, k in order:
            if k in out:
                continue
            if len(out) % 250 == 0:
                space()
                print("surface", n, len(out), len(tiles.requested), flush=True)
            out[k] = relief(p[k][0], tiles)
    return out, tiles.verified, tiles.requested


def geometries(row, p, rec):
    geoms = [p[k][0] for k in row]
    g = sh.union_all(geoms)
    clear = [p[k][0] for k in row if rec[k]["kind"] != "ski-through only"]
    return g, sh.union_all(clear) if len(clear) != len(row) else g


def worker(job):
    try:
        return measure(job)
    except (
        ValueError,
        IndexError,
        ArithmeticError,
        KeyError,
        sh.errors.GEOSException,
    ) as exc:
        return dict(
            stops=["measurement_pending"],
            error=type(exc).__name__,
            detail=str(exc)[:130],
        )


def task_key(row):
    return TMP / ("trial-" + sha("+".join(row).encode()))


def terrain_pass(rows, p, rec, tiles, cache_only=False, workers=5):
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(workers) as pool:
        tasks = {}
        for row in rows:
            if task_key(row).exists():
                continue
            g, base = geometries(row, p, rec)
            if base.is_empty:
                continue
            if cache_only and not all(
                tiles.path(k).is_file() and tiles.path(k).stat().st_size
                for k in view.keys(g)
            ):
                continue
            with guard():
                job = tiles.job(g, base)
            if job:
                tasks[row] = pool.submit(worker, job)
        print("MSR jobs", len(tasks), flush=True)
        for n, (row, future) in enumerate(tasks.items()):
            if n % 50 == 0:
                space()
                print("MSR", n, flush=True)
            result = future.result()
            if "error" in result:
                print("pending", result, flush=True)
            task_key(row).write_bytes(pickle.dumps(result))


def evidence(s, p, records, forest, rows, tiles, originals, env):
    from snowrecon_handoff_audit import match

    capacity = Capacity()
    codes = {
        climate.mesh_code(*x["low"][::-1])
        for x in [*rows.values(), *originals.values()]
        if "low" in x
    }
    snow = mesh_rows(codes)
    route = lru_cache(256)(bst.cat_route)

    def assess(keys, metrics, town, seed):
        g, base = geometries(keys, p, records)
        geoms = [p[k][0] for k in keys]
        refs = [p[k][1] for k in keys]
        _, errors = match(
            dict(
                parcel_count=len(keys),
                parcels=refs,
                parcel_geometries=[sh.geometry.mapping(h) for h in geoms],
            ),
            {(ref["所在"], ref["地番"]): h for ref, h in zip(refs, geoms)},
        )
        row = dict(
            lots=list(keys),
            area_m2=core.to_metres(g, core.local_crs(g)).area,
            audit="ok" if not errors else errors,
            ski_only=[k for k in keys if records[k]["kind"] == "ski-through only"],
            review={k: records[k]["review"] for k in keys if records[k]["review"]},
            **metrics,
        )
        row["stops"] = list(metrics["stops"])
        if errors:
            row["stops"].append("audit")
        row["seams"] = tom.seams(row, geoms)
        if any(a["width_m"] > 5 for a in row["seams"]):
            row["stops"].append("seam")
        if "low" in row and not row["stops"]:
            require(tiles.reserve(c.tiles(g)), "trial extent")
            with patch.object(tom, "snow", lambda pt: snow(town, pt)), patch.object(
                lidar, "surface", route_raster
            ):
                tom.judge(row, g, base, env[3], tiles, route)
            if row.get("cat_km"):
                row["cat_km_per_100m"] = row["cat_km"] * 100 / row["relief_1a"]
            if row["steep_test"]["verdict"] == "fail" and "steep" not in row["stops"]:
                row["stops"].append("steep")
            for k in keys:
                status = forest[k]["status"]
                if (
                    status in ("sliver_review", "forest_review")
                    and status not in row["needs"]
                ):
                    row["needs"].append(status)
            if "discretion" in row["needs"] and "tbar_flag" in row["needs"]:
                row["stops"].append("T-bar and vertical misses")
        if seed or not row["stops"]:
            row["capacity"] = capacity(town, g)
        if row["stops"]:
            row["status"] = row["stops"][0]
        return row

    with guard(), patch.object(
        core, "transformer", lru_cache(128)(core.transformer)
    ), patch.object(lidar, "load", tiles.load), patch.object(
        lidar, "prefetch", lambda g: None
    ):
        results = {}
        for n, i in enumerate(originals):
            site = s[i]
            space()
            for k in site["lots"]:
                require(tiles.reserve(c.tiles(p[k][0])), "seed DEM")
            require(
                tiles.reserve(c.tiles(sh.union_all([p[k][0] for k in site["lots"]]))),
                "seed extent",
            )
            results[i] = assess(site["lots"], originals[i], site["town"], True)
            print("seed", n, i[:12], results[i]["status"], flush=True)
        trials = {}
        towns = {k: x["town"] for x in s.values() for k in x["ring"]}
        for n, (row, r) in enumerate(rows.items()):
            if n % 50 == 0:
                space()
                print("judge", n, len(rows), flush=True)
            trials[row] = assess(row, r, towns[row[0]], False)
            if n % 50 == 49:
                print(
                    "at", n, Counter(r["status"] for r in trials.values()), flush=True
                )
    return (
        results,
        trials,
        dict(capacity=capacity.manifest),
        tiles.verified,
        tiles.requested,
    )


def shortlist(site, groups, heights, records, forest):
    """MSR the preferred sizes, all connected trims and all direct extensions.
    For deeper chains take each size’s leaders for relief, area, road contact,
    upper elevation and lowest return. The rest remain explicit screen-only rows."""
    chosen = set()
    leaders = {}
    for group in groups:
        if len(group) <= max(3, site["lot_count"] + 1):
            chosen.add(group)
            continue
        if not all("high_m" in heights[k] for k in group):
            continue
        if any(
            records[k]["kind"] != "clearable" or forest[k]["status"].endswith("_review")
            for k in group
        ):
            continue
        merit = (
            max(heights[k]["high_m"] for k in group)
            - min(heights[k]["low_m"] for k in group),
            sum(records[k]["road"] for k in group),
            sum(records[k]["area"] for k in group),
        )
        scores = (
            *merit,
            max(heights[k]["high_m"] for k in group),
            -min(heights[k]["low_m"] for k in group),
        )
        for index, value in enumerate(scores):
            key = len(group), index
            leaders[key] = max(leaders.get(key, ()), ((value, merit), group))
    chosen.update(row for merit, row in leaders.values())
    return chosen


def batch_eval(rows, limit=5000):
    s, p, f, m = stage("census", None)
    rec = stage("records", None)
    forest, _ = stage("forest", None)
    env = stage("env", None)
    t = Tiles(limit)
    with guard():
        for row in rows:
            for k in row:
                t.reserve(c.tiles(p[k][0]))
    metrics = {
        row: pickle.loads(task_key(row).read_bytes())
        for row in rows
        if task_key(row).exists()
    }
    return evidence(s, p, rec, forest, metrics, t, {}, env)


def fixed_views(keys, p, verified):
    """Freeze the ray terrain inventory before cat-window acquisition."""
    import snowrecon_backlog_105 as sight

    tiles = Tiles(0)
    tiles.verified = verified
    rays = mid.RayCache()
    targets = {
        k: v["point"]
        for k, v in b.read(inputs.VIEW_FIRST)["targets"].items()
        if k in ("niseko", "rusutsu", "furano", "yotei")
    }

    def load(x, y, z):
        if f"{z}/{x}/{y}" in tiles.verified:
            return tiles.load(x, y, z)

    views = {}
    with guard(), patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        for n, k in enumerate(sorted(keys)):
            if n % 50 == 0:
                space()
                print("LOS", n, len(keys), flush=True)
            views[k] = sight.viewpoints(p[k][0], load, rays, targets)
    return views, dict(rays=rays.pins, targets=targets)


def best_view(row, views):
    options = [views[k] for k in sorted(row) if "point" in views[k]]
    best = max(
        options,
        key=lambda x: (len(x["clear"]), "yotei" in x["clear"], x["point"][2]),
        default={},
    )
    return dict(
        point=best.get("point"),
        margins=best.get("margins"),
        clear=best.get("clear", []),
        unknown=sum(x["unknown"] for x in options),
    )


def route_raster(g):
    """Same halo and pixel origin as lidar.surface for the two callers that
    only read raw and src. Coverage and hashes come from the full MSR pass."""
    import math
    from rasterio.transform import from_origin

    left, top, right, bottom = lidar.tile_bounds(g, 17)
    raw = np.full(((bottom - top + 1) * 256, (right - left + 1) * 256), np.nan)
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            tile = lidar.load(x, y, 17)
            if tile is not None:
                i, j = (y - top) * 256, (x - left) * 256
                raw[i : i + 256, j : j + 256] = tile
    size = 2 * math.pi * 6378137
    pixel = size / 2**25
    return raw, from_origin(
        size * (left / 2**17 - 0.5), size * (0.5 - top / 2**17), pixel, pixel
    )


def zero_path(row, p, rec, tiles):
    """No descending edge can be drawn for a one-pixel winning patch."""
    g, base = geometries(row, p, rec)
    with patch.object(lidar, "load", tiles.load):
        ev = {}
        src = lidar.surface(g)
        r = lidar.verify(
            g, source=src, graded=b.graded_return, graded_within=base, evidence=ev
        )
        require(
            len(tom.rl.descent(ev["grid"], ev["return_mask"], ev["dst"])) == 1,
            "unexpected path error",
        )
        result = {
            k: r[k]
            for k in (
                "relief_1a",
                "coverage_ratio",
                "dem1a_sha256",
                "graded_3m",
                "graded_5m",
            )
        }
        result.update(
            median=r["return_msr"]["median"],
            p25=r["return_msr"]["p25"],
            steep_m=r["steep_msr"]["median"],
            path_length_m=0,
            path_drop_m=0,
            stops=["no descending edge"],
            status="no descending edge",
        )
        return result


def travel(proposals, p):
    import snowrecon_access as access

    folder = Path(
        os.environ.get(
            "SNOWRECON_ACCESS_SOURCES", Path.home() / ".cache/snowrecon/story/access"
        )
    )
    access.sources(folder)
    shapes = {
        code: sh.union_all([p[k][0] for k in row["lots"]])
        for code, row in proposals.items()
    }
    table = access.build(
        folder,
        [
            (
                "p1-wholesite",
                [[i, None, None, sh.geometry.mapping(g)] for i, g in shapes.items()],
            )
        ],
    )
    for code, g in shapes.items():
        result = whole.getting_there(g, table, code)
        proposals[code]["travel"] = {k: v[1] for k, v in result.items()}


def choice(i, trials):
    r = trials[i]
    d = r["delta"]
    return (
        len(r["lots"]),
        len(r["needs"]),
        -len(d["views"]),
        -d["vertical_m"],
        -d["drop_m"],
        -(d["days"] or 0),
        i,
    )


def as_track(line):
    # Retain original source precision for the measurements. Only simplify
    # display paths (the avoidance checks already used the complete paths).
    return sh.geometry.mapping(sh.force_2d(sh.geometry.shape(line)).simplify(0.000006))


def details(r, show=False):
    omit = {"lots", "paths", "steep_mask", "lift", "view"}
    out = {k: v for k, v in r.items() if k not in omit}
    if "view" in r:
        out["view"] = r["view"]
    if "needs" in r:
        out["tbar"] = bool(r.get("lift"))
    if r.get("steep_test", {}).get("verdict") == "steep_warning" and not r["stops"]:
        out["status"] = "steep_warning"
    if r.get("low"):
        out["shortfalls"] = {
            name: float(cut) - val
            for mode in ("natural", "graded")
            for name, (val, cut) in v.hb.terrain(dict(r, return_mode=mode)).items()
            if val is not None and val < cut
        }
    if show:
        out["paths"] = {k: as_track(line) for k, line in r.get("paths", {}).items()}
        if r.get("steep_mask"):
            out["steep_mask"] = r["steep_mask"]
        if r.get("lift"):
            out["paths"]["lift"] = as_track(r["lift"]["line"])
    return out


def neighbour_ledger(site, lots, parts, strips):
    """Explain non-membership on the actual archive graph, before simplification."""
    covered = {i for r in site["blocks"].values() for i in r["lots"]}
    covered.update(i for ids in site["untested"] for i in ids)
    eligible = [
        i
        for i, *_ in site["ring"]
        if lots[i]["kind"] in ("clearable", "ski-through only", "sliver_review")
    ]
    shapes = {i: parts[lots[i]["hash"]][0] for i, *_ in site["ring"]}
    edges = defaultdict(set)
    for a, z in b.graph([shapes[i] for i in eligible], strips):
        edges[eligible[a]].add(eligible[z])
        edges[eligible[z]].add(eligible[a])
    # Minimum extra lot count along any path from the complete seed.
    hops = dict.fromkeys(site["lots"], 0)
    queue = list(hops)
    for i in queue:
        for j in edges[i]:
            if j not in hops:
                hops[j] = hops[i] + 1
                queue.append(j)
    crs = core.local_crs(shapes[eligible[0]])

    def metric(i):
        g = core.to_metres(shapes[i], crs)
        return g if g.is_valid else sh.buffer(sh.make_valid(g), 0)

    base = {i: metric(i) for i in site["lots"]}
    out = {}
    for i, n, gap, _ in site["ring"]:
        if n != 1 or i in covered:
            continue
        g = metric(i)
        lengths = {
            str(k): b.shared_edge(h, g) if k < i else b.shared_edge(g, h)
            for k, h in base.items()
        }
        longest = max(lengths.values())
        minimum = len(base) + hops[i] if i in hops else None
        if i not in eligible:
            reason = (
                lots[i]["kind"]
                + " · "
                + ", ".join(
                    lots[i]["blocks"] or lots[i]["overlaps"] or ["ski area contact"]
                )
            )
        elif minimum is not None and minimum > 5:
            reason = f"Five-lot cap · shortest extension requires {minimum} lots"
        elif len(base) >= 5:
            reason = f"Five-lot cap · original already contains {len(base)} lots"
        elif gap > 0:
            reason = "Gap lacks a qualifying mapped strip connection"
        elif longest == 0:
            reason = "Point contact or seam without a shared edge"
        else:
            require(longest < b.MIN_SHARED_M, "unexplained connected neighbour")
            reason = f"Shared edge under {b.MIN_SHARED_M} m"
        out[str(i)] = dict(
            reason=reason,
            gap_m=gap,
            shared_edge_m=longest,
            edges_m=lengths,
            minimum_lots=minimum,
        )
    return out


def assemble(s, p, manifest, groups, records, heights, forest, views, base, measured):
    index = {k: i for i, k in enumerate(sorted(p))}
    ordered = []
    for k in index:
        r = records[k]
        ordered.append(dict(r, hash=k, forest=forest[k], native=heights[k]))
    proposals = {}
    totals = Counter()
    for ident, site in s.items():
        before = base[ident]
        before["view"] = best_view(site["lots"], views)
        site["original"] = details(before, True)
        ring = site["ring"]
        site["ring_counts"] = dict(Counter(x[0] for x in ring.values()))

        def contribution(k):
            members = [heights[h] for h in site["lots"]]
            lot = heights[k]
            if not all("high_m" in h for h in members + [lot]):
                return None
            return max(0, lot["high_m"] - max(h["high_m"] for h in members)) + max(
                0, min(h["low_m"] for h in members) - lot["low_m"]
            )

        site["ring"] = [
            [index[k], n, gap, contribution(k)] for k, (n, gap) in ring.items()
        ]
        site["lots"] = [index[k] for k in site["lots"]]
        site["untested"] = []
        trial = {}
        kept = []
        for keys in groups[ident]:
            ids = [index[k] for k in keys]
            if keys not in measured:
                require(len(keys) > 3, "preferred block missed")
                site["untested"].append(ids)
                continue
            row = measured[keys]
            row["view"] = best_view(keys, views)
            evidence = dict(row, delta=delta(row, before))
            key = sha("+".join(keys).encode())[:16]
            require(key not in trial, "duplicate block")
            if set(ids) == set(site["lots"]):
                why = "original"
            elif row["stops"]:
                why = row["stops"][0]
            elif not switches(row["needs"]) <= switches(site["needs"]):
                why = "additional needs"
            elif improvement(evidence, site):
                why = "proposed"
                kept.append(key)
                proposals[key] = row
            else:
                why = "no measured improvement"
            trial[key] = dict(details(evidence), lots=ids, reason=why)
        kept.sort(key=lambda k: choice(k, trial))
        site.update(blocks=trial, improvements=kept)
        if kept:
            top = proposals[kept[0]]
            trial[kept[0]].update(details(top, True))
        counts = Counter(row["reason"] for row in trial.values())
        site["constraints"] = dict(counts)
        totals.update(counts)
        totals["untested"] += len(site["untested"])
    strips = stage("env", None)[0][-1]
    for site in s.values():
        site["not_combined"] = neighbour_ledger(site, ordered, p, strips)
        totals["neighbours_not_combined"] += len(site["not_combined"])
    with guard():
        travel(proposals, p)
    for site in s.values():
        for key in site["improvements"]:
            site["blocks"][key]["travel"] = proposals[key]["travel"]
    return dict(
        manifest=manifest,
        lots=ordered,
        sites=s,
        totals=dict(totals),
        proposal=NOTICE,
        untested_reason="Deeper four/five-lot chain outside the size leaders selected for full replay. No gate verdict.",
        ring_columns=[
            "zero-based lot index",
            "ring",
            "distance_m",
            "extra_elevation_span_m",
        ],
        overlap_columns=["m²", "percent", "max_width_m"],
    )


def packet(d):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "lot_count",
            "site",
            "block",
            "town",
            "所在",
            "地番",
            "area_m2",
            "fingerprint",
            "needs",
            "lane",
            "vertical_delta_m",
            "length_delta_m",
            "drop_delta_m",
            "capacity_delta_days",
            "view_gained",
            "proposal",
        ]
    )
    for count in range(1, 6):
        for ident, s in d["sites"].items():
            for key in s["improvements"]:
                row = s["blocks"][key]
                change = row["delta"]
                if len(row["lots"]) != count:
                    continue
                for i in row["lots"]:
                    lot = d["lots"][i]
                    w.writerow(
                        [
                            count,
                            ident,
                            key,
                            s["town"],
                            lot["ref"]["所在"],
                            lot["ref"]["地番"],
                            lot["area"],
                            lot["hash"],
                            " + ".join(row["needs"]),
                            (
                                "ski-through only"
                                if lot["hash"] in row["ski_only"]
                                else "base"
                            ),
                            *[
                                change[k]
                                for k in ("vertical_m", "length_m", "drop_m", "days")
                            ],
                            " ".join(change["views"]),
                            NOTICE,
                        ]
                    )
    return buf.getvalue()


def selected(s, groups, heights, rec, forest):
    return set().union(
        *(shortlist(site, groups[key], heights, rec, forest) for key, site in s.items())
    )


def publish():
    s, p, _, m = stage("census", None)
    groups = stage("groups", None)
    rec = stage("records", None)
    forest, m["register"] = stage("forest", None)
    heights, inventory, _ = stage("heights", None)
    views, m["views"] = stage("views", None)
    base, _, info, verified, _ = stage("originals", None)
    cap = info["capacity"]
    measured = {}

    def merge(dest, src):
        for k, val in src.items():
            require(k not in dest or dest[k] == val, "conflicting source " + k)
            dest[k] = val

    merge(verified, inventory)
    for path in sorted(TMP.glob("complete*")):
        _, rows, meta, pins, _ = stage(path.name, None)
        require(not measured.keys() & rows.keys(), "duplicate replay")
        measured.update(rows)
        merge(verified, pins)
        for field in ["series", "tiles"]:
            merge(cap[field], meta["capacity"][field])
    require(
        set(measured) == selected(s, groups, heights, rec, forest), "unfinished replay"
    )
    t = Tiles(0)
    t.verified = verified
    for keys, row in measured.items():
        if "error" in row:
            require(
                row.pop("error") == "GEOSException"
                and "point array" in row.pop("detail"),
                "measurement error",
            )
            g, _ = geometries(keys, p, rec)
            require(t.reserve(c.tiles(g)), "path tiles")
            row.update(zero_path(keys, p, rec, t))
    with guard():
        m["jma"] = normals(s, base)
    m.update(
        capacity=cap,
        tiles=verified,
        observer_inventory=sorted(inventory),
        downloaded={
            path.stem.replace("-", "/"): (
                view.digest(path) if path.stat().st_size else "unavailable"
            )
            for path in sorted(TMP.glob("17-*.png"))
        },
    )
    return assemble(s, p, m, groups, rec, heights, forest, views, base, measured)


def write(d):
    space()
    CSV.write_text(packet(d))
    payload = inputs.stamped(inputs.P1_WHOLESITE, d)
    REPORT.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            default=lambda x: x.item(),
            allow_nan=False,
        )
        + "\n"
    )
    print(len(d["sites"]), len(d["lots"]), d["totals"])
    space()


def build(limit):
    s, p, f, _ = stage("census", census)
    require(
        all(not x["pending"] for x in s.values()),
        "missing pinned archives for this replay",
    )
    groups = stage("groups", survey)
    rec = stage("records", None)
    env = stage("env", None)
    with guard():
        forest, _ = stage("forest", lambda: register(s, p))
        heights, verified, _ = stage(
            "heights", lambda: lot_surfaces(s, p, Tiles(limit))
        )
    rows = sorted(selected(s, groups, heights, rec, forest), key=lambda r: (len(r), r))
    baseline()
    originals = {i: stage("seed-" + i, None) for i in s}
    stage(
        "originals",
        lambda: evidence(s, p, rec, forest, {}, Tiles(limit), originals, env),
    )
    terrain_pass(rows, p, rec, Tiles(limit))
    keys = set().union(*rows, *(site["lots"] for site in s.values()))
    stage("views", lambda: fixed_views(keys, p, verified))
    for n in range(0, len(rows), 400):
        stage("complete" + str(n), lambda: batch_eval(rows[n : n + 400], limit))
    write(publish())


def main():
    global TMP
    import tempfile

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--max-new-tiles",
        default=5000,
        type=int,
        choices=range(5001),
        metavar="0..5000",
    )
    args = ap.parse_args()
    TMP.mkdir(exist_ok=True)
    space()
    # Never load intermediate pickle files from a prior or shared workspace.
    with tempfile.TemporaryDirectory(dir=TMP) as private:
        TMP = Path(private)
        build(args.max_new_tiles)


if __name__ == "__main__":
    main()
