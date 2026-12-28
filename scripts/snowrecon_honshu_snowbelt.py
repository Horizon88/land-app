"""Plan A. Replay from a private, ignored source cache. Never emit owner data."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

from decimal import Decimal
from functools import lru_cache
from statistics import median
import numpy as np
import shapely as sh
import snowrecon_honshu_swarm_a as swarm
import snowrecon_batch as batch
from snowrecon_batch import core, climate, lidar, terrain


CACHE = Path(os.getenv("SNOWBELT_CACHE", ".scan/p1"))
SOURCES = Path("scripts/snowrecon_honshu_snowbelt_sources.json")
OUT = Path("docs/snowrecon_honshu_snowbelt.json")
PACKET = OUT.with_name("snowrecon_honshu_snowbelt_packet.csv")
PREFS = ("06", "15", "16", "20", "21")
NEW = dict(
    zip(
        "15225 15482 20602 20485 20486 16210 21604 21217 21203 06365 06203".split(),
        "魚沼市 津南町 栄村 白馬村 小谷村 南砺市 白川村 飛騨市 高山市 大蔵村 鶴岡市".split(),
    )
)
MLIT = "https://nlftp.mlit.go.jp/ksj/gml/data/"
JMA = "https://www.data.jma.go.jp/stats/etrn/"
PENDING = "P1 (pending acceptance)"


def read(path):
    return json.loads(Path(path).read_bytes())


def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def save(path, x):
    path.write_text(encode(x) + "\n")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1048576), b""):
            h.update(part)
    return h.hexdigest()


def download(item):
    name, url, expected = item
    path = CACHE / name
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".tmp")
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "600", url, "-o", str(tmp)], check=True)
        tmp.replace(path)
    actual = digest(path)
    if expected and actual != expected:
        raise ValueError("hash mismatch " + name)
    print(name, path.stat().st_size, flush=True)
    return name, dict(url=url, sha256=actual)


def moj(code):
    if code in NEW:
        result = json.loads(
            subprocess.check_output(
                [
                    "curl",
                    "-fsSLG",
                    "--retry",
                    "2",
                    "https://www.geospatial.jp/ckan/api/3/action/package_search",
                    "--data-urlencode",
                    "q=" + NEW[code] + " 登記所",
                    "--data",
                    "rows=100",
                ]
            )
        )
        (url,) = {
            r["url"]
            for p in result["result"]["results"]
            for r in p["resources"]
            if re.fullmatch(code + r"-\d+-2026.zip", Path(r["url"]).name)
        }
        expected = None
    else:
        r = EXISTING[code]
        url, expected = r["url"], r["sha256"]
    return download((Path(url).name, url, expected))


EXISTING = {
    Path(r["url"]).name[:5]: r
    for r in read("scripts/snowrecon_moj2026.json")
    if Path(r["url"]).name.startswith(("20", "15210", "15217", "15461", "15226"))
}
CODES = list(NEW) + sorted(EXISTING)


def extract(code):
    """Resolve split surfaces across every public-coordinate sheet before area filtering."""
    name, record = read(CACHE / (code + ".src"))
    if SOURCES.exists() and read(SOURCES).get(name) != record:
        raise ValueError(code)
    path = CACHE / name
    if digest(path) != record["sha256"]:
        raise ValueError(code)
    out = CACHE / (code + ".lots")
    with zipfile.ZipFile(path) as z:
        surfaces = (
            pair for xml in swarm.sheets(z) for pair in swarm.src.polygons(io.BytesIO(xml), labels=True)
        )
        with out.with_suffix(".part").open("w") as f:
            for g, p in batch.whole_lots(surfaces):
                print(encode([p, g.wkb_hex]), file=f)
    out.with_suffix(".part").replace(out)
    print("extracted", code, flush=True)


def spatial():
    known = read("data/snowrecon_permits.json")["_sources"]
    land = read("data/snowrecon_landuse.json")["sources"]
    for pref in PREFS:
        name = f"N03-20260101_{pref}_GML.zip"
        yield name, MLIT + "N03/N03-2026/" + name, land.get("N03_" + pref + ".zip", {}).get("sha256")
        for kind in ("A10", "A11", "A12", "A13", "A15"):
            name = f"{kind}-15_{pref}_GML.zip"
            pinned = land.get(name.replace("_GML", ""), {}).get("sha256")
            yield name, MLIT + kind + "/" + kind + "-15/" + name, known.get(name, pinned)
    for name in ("W01-14", "W09-05"):
        yield name + ".zip", MLIT + name[:3] + "/" + name + "/" + name + "_GML.zip", land[name + ".zip"][
            "sha256"
        ]
    for region in ("chubu", "tohoku"):
        name = region + ".pbf"
        yield name, f"https://download.geofabrik.de/asia/japan/{region}-261226.osm.pbf", read(
            "scripts/snowrecon_honshu_swarm_b_sources.json"
        )["sha256"][name]
    yield "amedas", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json", None
    for prec in ("48", "52", "54", "55"):
        yield "pref" + prec, JMA + "select/prefecture.php?prec_no=" + prec, None


def stations():
    table = read(CACHE / "amedas")
    for prec, pref in (("48", "20"), ("52", "21"), ("54", "15"), ("55", "16")):
        page = (CACHE / ("pref" + prec)).read_text()
        for key, st in sorted(table.items()):
            if not key.startswith(prec) or st["elems"][5] != "1":
                continue
            for spec in re.findall(r"viewPoint\('([^)]*)'\)", page):
                kind, block, name, _, d, m, e, n, *_ = spec.split("','")
                if name == st["kjName"] and [int(d), float(m)] == st["lat"] and [int(e), float(n)] == st["lon"]:
                    source = "amd" if kind == "a" else "sfc"
                    url = (
                        JMA
                        + f"view/nml_{source}_ym.php?prec_no={prec}&block_no={block}&year=&month=&day=&view=a4"
                    )
                    yield key, pref, st, source, url
                    break
            else:
                print("unmatched", key)


def meshes():
    for edition, manifest in (
        ("G02-12", "data/snowrecon_mesh.json"),
        ("G02-22", "scripts/snowrecon_g02_22.json"),
    ):
        hashes = read(manifest)["sha256"]
        for (
            tile
        ) in "5236 5237 5336 5337 5338 5436 5437 5438 5439 5536 5537 5538 5539 5637 5638 5639 5640 5738 5739 5740 5839 5840 5940".split():
            name = f"{edition}_{tile}-jgd_GML.zip"
            yield name, MLIT + "G02/" + edition + "/" + name, hashes.get(tile)


def normals():
    return [("normal" + key, url, None) for key, _, _, _, url in stations()]


def osm(region):
    import osmium
    import snowrecon_context as ctx
    import snowrecon_floor_check as floor
    import snowrecon_routes as routes

    ways = (
        osmium.FileProcessor(str(CACHE / (region + ".pbf")))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "aerialway",
                "disused:aerialway",
                "abandoned:aerialway",
                "abandoned:piste:type",
                "disused:piste:type",
                "piste:type",
                "disused:landuse",
                "abandoned:landuse",
                "landuse",
                "highway",
                "natural",
            )
        )
    )
    closed, active = {}, []
    with (CACHE / (region + ".roads")).open("w") as roads:
        for w in ways:
            t = w.tags
            if len(w.nodes) < 2:
                continue
            if t.get("highway") in routes.ROADS and routes.eligible(t):
                print(encode([(n.lon, n.lat) for n in w.nodes]), file=roads)
            if not (
                any(
                    t.get(k)
                    for k in (
                        "aerialway",
                        "disused:aerialway",
                        "abandoned:aerialway",
                        "piste:type",
                        "disused:piste:type",
                        "abandoned:piste:type",
                    )
                )
                or any(t.get(k) == "winter_sports" for k in ("landuse", "disused:landuse", "abandoned:landuse"))
            ):
                continue
            tags = dict(t)
            if ctx.closed(tags) or tags.get("piste:abandoned") == "yes":
                closed[w.id] = [(n.lon, n.lat) for n in w.nodes]
            elif floor.active(tags) and (
                tags.get("aerialway") in floor.LIFTS or tags.get("landuse") == "winter_sports"
            ):
                active.append(
                    dict(
                        type="way",
                        id=w.id,
                        tags={k: tags[k] for k in ("aerialway", "landuse") if k in tags},
                        geometry=[dict(lon=n.lon, lat=n.lat) for n in w.nodes],
                    )
                )
    save(CACHE / (region + ".ski"), [closed, active])


@lru_cache(None)
def borders(pref):
    import pyogrio.raw

    version = f"N03-20260101_{pref}"
    path = CACHE / (version + "_GML.zip")
    meta, _, _, cols = pyogrio.raw.read(
        f"/vsizip/{path.resolve()}/{version}.shp", columns=["N03_004", "N03_007"], read_geometry=False
    )
    names, codes = [cols[list(meta["fields"]).index(k)] for k in ("N03_004", "N03_007")]
    with zipfile.ZipFile(path) as z:
        raw = json.loads(z.read(version + ".geojson"))["features"]
    parts = defaultdict(list)
    for f in raw:
        p = f["properties"]
        code = p["N03_007"]
        if code in CODES:
            parts[code].append(sh.geometry.shape(f["geometry"]).buffer(0))
    return dict(zip(codes, names)), {k: sh.union_all(v) for k, v in parts.items()}


def depth_table(cells, edition):
    hashes = {n[7:11]: digest(CACHE / n) for n, _, _ in meshes() if n.startswith(edition)}
    climate.CACHE = CACHE
    missing = {c[:4] for c in cells} - set(hashes)
    if missing:
        raise ValueError(missing)
    return climate.load_mesh(set(cells), hashes, source=edition)


def station_rows():
    rows = []
    for key, pref, st, source, _ in stations():
        html = (CACHE / ("normal" + key)).read_text()

        def cells(label):
            row = re.search(f'<th scope="row">{label}</th>(.*?)</tr>', html, re.S)
            return re.findall(r"<td[^>]*>(.*?)</td>", row[1]) if row else []

        annual, years = cells("年"), cells("統計期間")
        i = 8 if source == "amd" else 9
        if "最深積雪" not in html or len(annual) != {"amd": 14, "sfc": 17}[source] or len(years) != len(annual):
            raise ValueError(key)
        if re.findall(r"\d{4}", years[i]) != ["1991", "2020"] or not annual[i].strip().isdigit():
            print("no full normal", key, years[i], annual[i])
            continue
        cell = climate.mesh_code(*(st[k][0] + st[k][1] / 60 for k in ("lat", "lon")))
        rows.append(dict(id=key, pref=pref, cell=cell, annual_cm=int(annual[i])))
    depths = depth_table([r["cell"] for r in rows], "G02-22")
    for r in rows:
        cm = depths.get(r["cell"])
        r.update(mesh_cm=cm, residual_cm=None if cm is None else r["annual_cm"] - cm)
    return rows


def residuals(rows):
    r = [x["residual_cm"] for x in rows if x["residual_cm"] is not None]
    mid = median(r) if r else None
    return dict(n=len(r), median_cm=mid, mad_cm=median([abs(x - mid) for x in r]) if r else None)


def calibration():
    import snowrecon_floor_check as floor

    floor.CACHE = CACHE
    rows = station_rows()
    stats = residuals(rows)
    region = {}
    import pyogrio.raw

    for pref in PREFS[1:]:
        version = f"N03-20260101_{pref}"
        path = CACHE / (version + "_GML.zip")
        gs = sh.from_wkb(pyogrio.raw.read(f"/vsizip/{path.resolve()}/{version}.shp", columns=[])[2])
        region[pref] = sh.STRtree(gs)
    _, ways = read(CACHE / "chubu.ski")
    # Apply the floor audit's active lift membership and lift end sampling.
    points = [
        tuple(sh.box(*sh.total_bounds(tree.geometries)).centroid.coords[0][::-1]) for tree in region.values()
    ]
    areas = []
    for el, lifts in floor.candidates(ways, points, 600):
        if len(lifts) < 3:
            continue
        mid = floor.polygon(el).representative_point()
        prefs = [k for k, t in region.items() if len(t.query(mid, predicate="intersects"))]
        if len(prefs) == 1:
            areas.append((prefs[0], el, lifts))
    urls = {floor.tile(p, True)[0] for _, _, lifts in areas for w in lifts for p in floor.endpoints(w)}
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(floor.download, sorted(urls)))
    majors = []
    for pref, el, lifts in areas:
        base, top = floor.extremes(lifts, lambda p: floor.elevation(p, True))
        row = dict(
            pref=pref,
            osm=el["id"],
            base_m=base[0],
            top_m=top[0],
            lifts=len(lifts),
            cell=climate.mesh_code(*base[2][::-1]),
        )
        if climate.major(row):
            majors.append(row)
    depths = depth_table([r["cell"] for r in majors], "G02-22")
    for r in majors:
        r["base_mesh_cm"] = depths.get(r["cell"])
    fit = climate.operator_fit(
        dict(
            basis="mesh_cm",
            threshold=None,
            se=None,
            floor_suspect=True,
            areas=[r for r in majors if r["base_mesh_cm"] is not None],
        )
    )
    flag = (
        "uncalibrated"
        if stats["n"] < 20 or not fit["eligible"]
        else "bias" if abs(stats["median_cm"]) > 15 else "ok"
    )
    print("insufficient" if stats["n"] < 20 else stats, fit, flag, flush=True)
    save(
        CACHE / "calibration",
        dict(
            region="Hokuriku-Shinetsu",
            flag=flag,
            stations=rows,
            stats=stats,
            majors=majors,
            fit=fit,
            by_pref={p: residuals([r for r in rows if r["pref"] == p]) for p in PREFS[1:]},
        ),
    )


def pieces(g):
    """Split long polygons for local distance queries, preserving holes and borders."""
    if g.is_empty:
        return
    if sh.get_num_coordinates(g) < 1200:
        yield g if g.is_valid else g.buffer(0)
        return
    a, b, c, d = g.bounds
    if c - a >= d - b:
        boxes = [(a - 1, b - 1, (a + c) / 2, d + 1), ((a + c) / 2, b - 1, c + 1, d + 1)]
    else:
        boxes = [(a - 1, b - 1, c + 1, (b + d) / 2), (a - 1, (b + d) / 2, c + 1, d + 1)]
    for bounds in boxes:
        yield from pieces(sh.clip_by_rect(g, *bounds))


def projected(pref):
    return 32653 if pref in ("16", "21") else 32654


def shape_files(pref, layer):
    import pyogrio.raw

    kind = "A12" if layer == "06" else "A13"
    path = CACHE / f"{kind}-15_{pref}_GML.zip"
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(layer + ".shp")]
    if not names:
        raise ValueError((pref, layer))
    for name in names:
        raw = pyogrio.raw.read(f"/vsizip/{path.resolve()}/{name}", columns=[])[2]
        for g in sh.from_wkb(raw):
            if g is not None:
                yield from pieces(g)


def slice_layers(pref):
    for layer in ("06", "08", "09", "10"):
        path = CACHE / f"{pref}-{layer}.wkb"
        if not path.exists():
            features = list(shape_files(pref, layer))
            path.write_bytes(sh.GeometryCollection(list(core.to_metres(features, projected(pref)))).wkb)
            print(pref, layer, len(features), flush=True)


@lru_cache(1)
def forest(pref):
    return {
        k: sh.STRtree(list(sh.from_wkb((CACHE / f"{pref}-{k}.wkb").read_bytes()).geoms))
        for k in ("06", "08", "09", "10")
    }


def has_overlap(tree, gs, margin=None):
    mask = np.zeros(len(gs), dtype=bool)
    if margin is not None:
        mask[tree.query(gs, predicate="dwithin", distance=margin)[0]] = True
    else:
        i, j = tree.query(gs, predicate="intersects")
        mask[i[sh.relate_pattern(gs[i], tree.geometries[j], "T********")]] = True
    return mask


def lot_pool(code):
    pref = code[:2]
    names, boundaries = borders(pref)
    area = boundaries[code]
    sh.prepare(area)
    trees = forest(pref)
    counts = Counter(lots=0, p1_lots=0, connectors=0, seeds=0, assemblies=0, terrain_passes=0, unmeasured=0)
    rows = []
    with (CACHE / (code + ".lots")).open() as f:
        from itertools import islice

        while True:
            chunk = [json.loads(line) for line in islice(f, 10000)]
            if not chunk:
                break
            counts["lots"] += len(chunk)
            labels, wkbs = zip(*chunk)
            gs = sh.from_wkb(wkbs)
            metric = core.to_metres(gs, projected(pref))
            sizes = sh.area(metric)
            ok = (sh.get_type_id(gs) == 3) & sh.covers(area, gs)
            counts["outside_or_multipart"] += int((~ok).sum())
            national = has_overlap(trees["08"], metric, 30)
            protect = has_overlap(trees["10"], metric, 30)
            plan = has_overlap(trees["09"], metric, 30)
            p1 = ok & ~national & ~protect & ~plan
            counts["p1_lots"] += int(p1.sum())
            possible = ok & ~national & (sizes >= 1000)
            ids = np.flatnonzero(possible)
            if not len(ids):
                continue
            farm = has_overlap(trees["06"], metric[ids])
            counts["farm"] += int(farm.sum())
            ids = ids[~farm]
            through = has_overlap(trees["10"], metric[ids]) & has_overlap(trees["09"], metric[ids])
            for i, h in zip(ids, through):
                if not p1[i] and not h:
                    continue
                counts["connectors"] += int(sizes[i] < 20000)
                rows.append([labels[i], wkbs[i], bool(h), round(float(sizes[i]), 2)])
    save(CACHE / (code + ".pool"), [names[code], counts, rows])
    print(code, counts, len(rows), flush=True)


def region(code):
    return "tohoku" if code.startswith("06") else "chubu"


def seeds(pref):
    """Area continuity is always tested on original unrounded lots."""
    closed, _ = read(CACHE / (region(pref) + ".ski"))
    areas = borders(pref)[1]
    result = {k: [] for k in areas}
    for key, xy in sorted(closed.items()):
        if len(xy) < 2:
            continue
        line = sh.LineString(xy)
        geometry = sh.Polygon(xy).buffer(0) if line.is_ring else line
        for code, boundary in areas.items():
            if boundary.intersects(geometry):
                result[code].append(
                    dict(
                        way=int(key), geometry=sh.geometry.mapping(swarm.zone(geometry, 300).simplify(0.000003))
                    )
                )
    save(CACHE / (pref + ".seeds"), result)
    print(pref, {k: len(v) for k, v in result.items()}, flush=True)


def roads(region_name):
    # Partition approved road lines into town windows for repeated low-point checks.
    from itertools import islice
    from contextlib import ExitStack

    bounds = {
        k: v.envelope.buffer(0.03) for p in PREFS if region(p) == region_name for k, v in borders(p)[1].items()
    }
    with ExitStack() as stack:
        out = {k: stack.enter_context((CACHE / (k + ".road")).open("w")) for k in bounds}
        f = stack.enter_context((CACHE / (region_name + ".roads")).open())
        while True:
            lines = list(islice(f, 10000))
            if not lines:
                break
            gs = sh.from_geojson(['{"type":"LineString","coordinates":' + s + "}" for s in lines])
            tree = sh.STRtree(gs)
            for k, g in bounds.items():
                out[k].writelines(lines[i] for i in sorted(tree.query(g)))


def links(gs, metric):
    tree = sh.STRtree(gs)
    adj = defaultdict(set)
    left, right = tree.query(gs, predicate="touches")
    keep = left < right
    left, right = left[keep], right[keep]
    lengths = sh.length(sh.intersection(metric[left], metric[right]))
    for i, j in zip(left[lengths >= batch.MIN_SHARED_M], right[lengths >= batch.MIN_SHARED_M]):
        adj[int(i)].add(int(j))
        adj[int(j)].add(int(i))
    return adj


def grow(pool, windows):
    """Start each lane independently. Grow by largest shared-edge neighbour, up to six."""
    if not pool:
        return []
    gs = sh.from_wkb([p[1] for p in pool])
    adj = links(gs, core.to_metres(gs, core.local_crs(gs[0])))
    focus = sh.union_all([sh.geometry.shape(w["geometry"]) for w in windows])
    priority = sh.intersects(gs, focus)
    result = []

    def rank(i):
        return (not priority[i], -pool[i][3], i)

    for through in (False, True):
        used = set()
        for start in sorted(range(len(pool)), key=rank):
            if pool[start][2] or start in used:
                continue
            upper = [i for i in adj[start] if pool[i][2]]
            if through and not upper:
                continue
            group = [start]
            if through:
                group.append(min(upper, key=rank))
            while len(group) < 6:
                opts = {j for i in group for j in adj[i] if pool[i][2] == pool[j][2]}
                opts -= used.union(group)
                if not opts:
                    break
                group.append(min(opts, key=rank))
            if not through and sum(pool[i][3] for i in group) < 20000 and not priority[start]:
                continue
            used.update(i for i in group if not pool[i][2])
            result.append(sorted(group, key=lambda i: (pool[i][2], i)))
    return result


def prepare(code):
    if not (CACHE / (code + ".pool")).exists():
        lot_pool(code)
    town, counts, pool = read(CACHE / (code + ".pool"))
    windows = read(CACHE / (code[:2] + ".seeds"))[code]
    groups = grow(pool, windows)
    print(code, town, len(pool), len(groups), sum(any(pool[i][2] for i in g) for g in groups), flush=True)
    save(CACHE / (code + ".groups"), groups)


@lru_cache(1)
def land_layers(pref):
    envelope = sh.box(*sh.total_bounds(list(borders(pref)[1].values())))
    zones = []
    for layer in ("A10", "A11", "A15", "W01", "W09"):
        name = {"W01": "W01-14.zip", "W09": "W09-05.zip"}.get(layer, f"{layer}-15_{pref}_GML.zip")
        for props, g in batch.land.features(CACHE / name, envelope.bounds):
            if layer == "A15":
                kind = {"1": "wildlife", "2": "wildlife_special"}.get(props["A15_004"])
            elif layer.startswith("W"):
                kind = layer
            else:
                kind = batch.land.LAYERS[props["LAYER_NO"]]
            if kind:
                zones.append((kind, "", g if g.is_valid else g.buffer(0)))
    return None, None, zones, sh.STRtree([g for _, _, g in zones]), None, None


def tiles(g, z):
    l, t, r, b = lidar.tile_bounds(g, z)
    return [(x, y) for x in range(l, r + 1) for y in range(t, b + 1)]


OFFLINE_PINS = None


def surface(g, z):
    os.environ["SNOWRECON_DEM_CACHE"] = str(CACHE.resolve())
    layer = "dem1a_png" if z == 17 else "dem5a_png"
    keys = tiles(g, z)
    if OFFLINE_PINS is not None:
        for x, y in keys:
            name = f"{layer}-{z}-{x}-{y}.png"
            if name not in OFFLINE_PINS or not (CACHE / name).exists():
                raise ValueError("missing pinned tile " + name)
    else:
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda xy: lidar.load(*xy, z, layer) is not None, keys))
    return lidar.surface(g, layer)


def hypotheses(code):
    _, _, pool = read(CACHE / (code + ".pool"))
    for group in read(CACHE / (code + ".groups")):
        parcels = [
            dict(label, through=h, area_m2=size, geometry=sh.geometry.mapping(sh.from_wkb(wkb)))
            for label, wkb, h, size in (pool[i] for i in group)
        ]
        yield sorted(parcels, key=lambda p: (p["through"], p["所在"], p["地番"]))


def union(parcels):
    return sh.union_all([sh.geometry.shape(p["geometry"]) for p in parcels])


def coverage(code):
    result = []
    for parcels in hypotheses(code):
        g = union(parcels)
        status = batch.status(g, land_layers(code[:2]))
        _, _, ratio, _, _ = surface(g, 17)
        # Cache the backup before the cross-town gap fraction is known.
        surface(g, 15)
        result.append([status, ratio])
        lidar.dem._raw.clear()
    print("coverage", code, Counter(s for s, _ in result), sum(r < 1 for _, r in result), flush=True)
    save(CACHE / (code + ".coverage"), result)


def robust(g, source, step):
    if step == 3:
        stats = lidar.msr(g, source=source)
        if stats is None:
            return None
        spans, runs = stats["return_msr"]["estimates"], stats["steep_msr"]["estimates"]
    else:
        spans, runs = [], []
        for x in range(4):
            for y in range(4):
                grid, _, mask = lidar.resample(g, *source[:2], 5, (x / 4, y / 4))
                metrics, span = lidar.diagnose(grid, mask, 5)
                if not metrics:
                    return None
                spans.append(span)
                runs.append(metrics["steep_max_run_m"])
    mid, q = map(float, np.percentile(spans, [50, 25]))
    return dict(
        median_m=mid,
        p25_m=q,
        max_steep_m=max(runs),
        passed=mid >= batch.inputs.RETURN_MIN
        and q >= batch.inputs.RETURN_P25_MIN
        and max(runs) < batch.inputs.STEEP_LIMIT,
    )


def fingerprint(code, parcels):
    ids = sorted((code, p["所在"], p["地番"]) for p in parcels)
    return hashlib.sha256(encode(ids).encode()).hexdigest()


@lru_cache(1)
def road_index(code):
    with (CACHE / (code + ".road")).open() as f:
        return sh.STRtree(sh.from_geojson(['{"type":"LineString","coordinates":' + s + "}" for s in f]))


RELIEF_MIN_M = 150
DISCRETION_MARGIN_M = 5
VERTICAL_GATES = {"relief": ("G4", "relief_m"), "return": ("G6", "return_m")}


def single_shortfall(row):
    """Keep the failing gate false. Only one exact vertical miss can advance."""
    reason = row["first_stop"]
    if reason not in VERTICAL_GATES:
        return None
    gate, field = VERTICAL_GATES[reason]
    value = row[field]
    if value is None or row["gates"][gate] is not False:
        return None
    limit = RELIEF_MIN_M if reason == "relief" else batch.inputs.RETURN_MIN
    shortfall = Decimal(limit) - Decimal(str(value))
    if not 0 < shortfall <= DISCRETION_MARGIN_M:
        return None
    # Snow is attached after the terrain replay. Require it before issuing a card.
    if any(row["gates"].get(f"G{i}") is not True for i in range(9) if f"G{i}" not in (gate, "G7")):
        return None
    return shortfall


def discretion_cards(rows):
    cards = []
    for row in rows:
        gap = single_shortfall(row)
        stats = row["robustness"] or {}
        if (
            gap is None
            or row["gates"].get("G7") is not True
            or row["snow_v2"] != "pass"
            or row["dem"] != "DEM1A"
            or row["provisional_dem"]
            or row["lane"] != "strict"
            or stats.get("median_m", 0) < batch.inputs.RETURN_MIN - DISCRETION_MARGIN_M
            or stats.get("p25_m", 0) < batch.inputs.RETURN_P25_MIN - DISCRETION_MARGIN_M
            or stats.get("max_steep_m", float("inf")) >= batch.inputs.STEEP_LIMIT
        ):
            continue
        reason = row["first_stop"]
        limit = RELIEF_MIN_M if reason == "relief" else batch.inputs.RETURN_MIN
        value = row[VERTICAL_GATES[reason][1]]
        cards.append(
            dict(
                key=row["key"],
                tier="discretion",
                base_status=PENDING,
                measured_m=value,
                median_m=stats["median_m"],
                p25_m=stats["p25_m"],
                shortfall_m=str(gap),
                caption=f"{reason} {value} m - {gap} m under {limit} m, included by discretion",
            )
        )
    return cards


def measure(code, parcels, status, ratio, backup):
    through = any(p["through"] for p in parcels)
    g = union(parcels)
    base = union([p for p in parcels if not p["through"]])
    row = dict(
        key=fingerprint(code, parcels),
        code=code,
        origin="A-snowbelt",
        stage="seed",
        site=None,
        parcels=parcels,
        lane="base+ski-through" if through else "strict",
        registry={"status": "hold"},
        a13_09_outside_30m=True,
        base_status=PENDING,
        land=status,
        coverage1=ratio,
        tile_ids=[f"17/{x}/{y}" for x, y in tiles(g, 17)] if ratio < 1 else [],
        low=None,
        road_m=None,
        dem=None,
        relief_m=None,
        return_m=None,
        steep_m=None,
        robustness=None,
        provisional=True,
        provisional_dem=True,
        p1_candidate=False,
    )
    gates = dict.fromkeys(("G" + str(i) for i in range(9)))
    row["gates"] = gates
    gates.update(G0=True, G1=status in ("none", "notice"))
    # Measure even land-use stops to provide snow diagnostics wherever a low exists.
    for z in [15] if backup or ratio < 1 else [17, 15]:
        source = surface(g, z)
        if source[2] != 1:
            continue
        step, dem = (3, "DEM1A") if z == 17 else (5, "DEM5A")
        grid, dst, inside = lidar.resample(g, *source[:2], step)
        m, masks = terrain.diagnose(grid, inside, step, dem)
        if m:
            break
    else:
        gates["G3"] = False
        row["first_stop"] = "land" if not gates["G1"] else "no_dem"
        return row
    y, x = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)
    low = core.from_metres(sh.Point(dst * (x + 0.5, y + 0.5)), core.local_crs(g))
    distance, road = batch.access(low.coords[0], road_index(code))
    # The shared diagnostic rounds for display. Compare the original pixel spans.
    relief = float(np.ptp(grid[inside]))
    connected = grid[masks["return"]]
    descent = float(np.ptp(connected)) if connected.size else 0.0
    gates.update(
        G2=base.covers(low),
        G3=True,
        G4=relief >= RELIEF_MIN_M,
        G5=not m["steep_sustained"],
        G6=descent >= batch.inputs.RETURN_MIN,
        G8=distance <= 1000,
    )
    row.update(
        low=list(low.coords[0]),
        road_m=round(distance, 2) if road else None,
        dem=dem,
        provisional=z != 17,
        provisional_dem=z != 17,
        relief_m=relief,
        return_m=descent,
        steep_m=m["steep_max_run_m"],
    )
    for gate, reason in (
        ("G1", "land"),
        ("G2", "low_outside_base"),
        ("G4", "relief"),
        ("G5", "steep"),
        ("G6", "return"),
        ("G8", "road"),
    ):
        if not gates[gate]:
            row["first_stop"] = reason
            if single_shortfall(row) is not None and z == 17 and not through:
                row["robustness"] = robust(g, source, step)
            return row
    test = robust(g, source, step)
    row["robustness"] = test
    if not test or not test["passed"]:
        row["first_stop"] = "robustness"
    elif through:
        row["first_stop"] = "registry"
    elif z == 15:
        row["first_stop"] = "provisional"
    else:
        row.update(first_stop="pending", p1_candidate=True)
    return row


def snow(rows, cal):
    floors = read("data/snowrecon_snowline.json")
    cells = [climate.mesh_code(*r["low"][::-1]) if r["low"] else None for r in rows]
    for edition in ("G02-12", "G02-22"):
        depths = depth_table(set(cells) - {None}, edition)
        fit = floors[climate.region_key(edition)]["Tohoku"]
        for r, cell in zip(rows, cells):
            cm = depths.get(cell)
            v1 = climate.verdict(cm, fit["mesh_cm_star"], fit["mesh_se_cm"])
            v2 = climate.verdict(cm, fit["floor_v2"]["threshold"], fit["floor_v2"]["se"])
            if edition == "G02-12":
                r.update(snow_g02_12_v1=v1, snow_g02_12_v2=v2, snow_v1=v1, snow_v2=v2, snow_cm=cm)
                r["gates"]["G7"] = None if v2 is None else v2 == "pass"
            else:
                regional = cal["fit"]
                verdict = (
                    None
                    if r["code"][:2] == "06" or cal["flag"] == "uncalibrated"
                    else climate.verdict(cm, regional["threshold"], regional["se"])
                )
                r.update(snow_g02_22_v1=v1, snow_g02_22_v2=v2, snow_g02_22_cm=cm, snow_regional_g02_22=verdict)


def packet(rows):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["所在", "地番", "code", "lane", "area_m2", "checks"])
    for r in rows:
        if r["first_stop"] == "registry":
            for p in r["parcels"]:
                writer.writerow(
                    [
                        p["所在"],
                        p["地番"],
                        r["code"],
                        r["lane"],
                        p["area_m2"],
                        "甲区 所有者区分 / 乙区 地上権・分収契約",
                    ]
                )
    return stream.getvalue()


def assemble(codes, unavailable=()):
    cal = read(CACHE / "calibration")
    coverage_by_code = {code: read(CACHE / (code + ".coverage")) for code in codes if code not in unavailable}
    ratios = [r for pairs in coverage_by_code.values() for _, r in pairs]
    gaps = sum(r < 1 for r in ratios)
    backup = gaps > 0.4 * len(ratios)
    rows, towns = [], {}
    for code in codes:
        if code in unavailable:
            towns[code] = dict(
                source_unavailable=True,
                lots=0,
                p1_lots=0,
                seeds=0,
                assemblies=0,
                first_stops={},
                terrain_passes=0,
                unmeasured=0,
            )
            continue
        name, counts, _ = read(CACHE / (code + ".pool"))
        pairs = coverage_by_code[code]
        groups = list(hypotheses(code))
        if len(groups) != len(pairs):
            raise ValueError(code)
        results = []
        for parcels, (status, ratio) in zip(groups, pairs):
            results.append(measure(code, parcels, status, ratio, backup))
            lidar.dem._raw.clear()
        stops = Counter(r["first_stop"] for r in results)
        counts.update(
            town=name,
            windows=read(CACHE / (code[:2] + ".seeds"))[code],
            seeds=len(pairs),
            assemblies=len(groups),
            first_stops=stops,
            terrain_passes=sum(stops[k] for k in ("pending", "provisional", "registry")),
            dem1a_gaps=sum(r < 1 for _, r in pairs),
            unmeasured=len(groups) - sum(stops.values()),
        )
        towns[code] = counts
        rows.extend(results)
        print(code, name, len(rows), stops, flush=True)
    snow(rows, cal)
    return dict(
        status=PENDING,
        calibration=cal,
        discretion_margin_m=DISCRETION_MARGIN_M,
        discretion_cards=discretion_cards(rows),
        towns=towns,
        rows=rows,
        dem1a_gaps=gaps,
        primary="DEM5A" if backup else "DEM1A",
    )


def tile_pin(path):
    layer, z, x, y = path.stem.split("-")
    url = lidar.dem.GSI.format(layer=layer, z=z, x=x, y=y)
    return dict(url=url, sha256=digest(path), missing=not path.stat().st_size)


def pin_sources():
    """Initial inventory after acquisition. Adding GSI tiles is an explicit operation."""
    pins = read(SOURCES) if SOURCES.exists() else {}
    if not pins:
        for name, url, expected in [*spatial(), *meshes(), *normals()]:
            actual = digest(CACHE / name)
            if expected and expected != actual:
                raise ValueError(name)
            pins[name] = dict(url=url, sha256=actual)
        for code in CODES:
            name, pin = read(CACHE / (code + ".src"))
            if digest(CACHE / name) != pin["sha256"]:
                raise ValueError(code)
            pins[name] = pin
    for path in CACHE.glob("dem*_png-*.png"):
        pin = tile_pin(path)
        if pins.setdefault(path.name, pin) != pin:
            raise ValueError(path.name)
    save(SOURCES, pins)


def validate_sources(fetch=False):
    pins = read(SOURCES)
    available = set()
    for name, pin in pins.items():
        path = CACHE / name
        code = name[:5] if re.fullmatch(r"[0-9]{5}-[0-9]+-2026\.zip", name) else None
        try:
            if fetch and not path.exists():
                if pin.get("missing"):
                    path.touch()
                else:
                    download((name, pin["url"], pin["sha256"]))
            if digest(path) != pin["sha256"]:
                raise ValueError(name)
        except (FileNotFoundError, ValueError, subprocess.CalledProcessError):
            if code is None:
                raise
            print("source_unavailable", code)
            continue
        if code:
            if fetch:
                save(CACHE / (code + ".src"), [name, pin])
            available.add(code)
    print(len(pins), "source pins checked", len(available), "MOJ towns", flush=True)
    return set(CODES) - available


def sources():
    if SOURCES.exists():
        validate_sources(fetch=True)
        return
    for item in [*spatial(), *meshes()]:
        download(item)
    for item in normals():
        download(item)
    for code in CODES:
        save(CACHE / (code + ".src"), moj(code))
    pin_sources()


def scan(code):
    if code not in CODES + list(PREFS):
        raise ValueError(code)
    unavailable = validate_sources()
    for town in sorted(CODES):
        if town.startswith(code) and town not in unavailable:
            extract(town)
            slice_layers(town[:2])
            lot_pool(town)
            prepare(town)
            coverage(town)


def publish():
    global OFFLINE_PINS
    unavailable = validate_sources()
    OFFLINE_PINS = read(SOURCES)
    try:
        data = assemble(sorted(CODES), unavailable)
    finally:
        OFFLINE_PINS = None
    check(data, writing=True)
    PACKET.write_text(packet(data["rows"]))
    save(OUT, batch.inputs.stamped(str(OUT), data))


ROW_KEYS = set(
    """a13_09_outside_30m base_status code coverage1 dem first_stop gates key land lane low origin
    p1_candidate parcels provisional provisional_dem registry relief_m return_m road_m robustness site snow_cm
    snow_g02_12_v1 snow_g02_12_v2 snow_g02_22_cm snow_g02_22_v1 snow_g02_22_v2 snow_regional_g02_22
    snow_v1 snow_v2 stage steep_m tile_ids""".split()
)
STOPS = set(
    "land low_outside_base relief steep return road no_dem robustness pending provisional registry".split()
)
PLACES = set(
    """
ほなみ町 上切町 上原 上原新田 上名川字早田川 上名川字東山 上新井 上田沢字中野 上田沢字西ノ内
上畑町 上野 下一日市 下倉 下山添字庄南 下条中島 中 中島 中川
中野市 丸岡字鳥飼 二日町 五箇 仁田 伊勢原町 余川 信濃町 内島
出川町 出川１丁目 切添町 北京田字下鳥ノ巣 北茅原町 北鐙坂 十日町 十日町市 南田中
南砺市 南鐙坂 南魚沼市 古川町数河 古町 四十日 国際町 堀之内 堂島新田
塚原１丁目 塩沢 大倉 大字三俣 大字上木島 大字上郷宮野原 大字佐野 大字南山 大字古海
大字古間 大字和田 大字土樽 大字堺 大字夜間瀬 大字寿 大字平岡 大字御母衣 大字柏原
大字牧 大字猪野山 大字発地 大字神林 大字神立 大字秋成 大字笹賀 大字芦田 大字芦田八ケ野
大字藪原 大字西条 大字谷内 大字軽井沢 大字飯山 大宝寺字日本国 大山字向町 大山字天保恵 大崎
大杉新田 大沢 大白川 大網字中ノ平 大蔵村 大鳥字誉故 奈川 妙高市 姥島新田
安曇 宮 宮川 宮村下新田 家中新町 寿町１丁目 寿町２丁目 寿町３丁目 寿町４丁目
小屋北１丁目 小屋北２丁目 小屋南１丁目 小岩川字大磯 小平尾 小根岸 小泉 小谷村 山ノ内町
山崎新田 山田字油田 島新田 市場 新堀新田 新形字鳥巣 日枝字小真木原 早田字戸ノ浦 朝暘町
木島平村 木祖村 木落 本町六の一丁目 本町六の二丁目 本町西１丁目 東中 東原町 松本市
柳古新田 栃屋字天保恵 栄村 桐生町２丁目 桐生町３丁目 桜新町 梓川上野 梓川倭 梓川梓
樺野沢 樺野沢新田 泉新田 泉町 波田 津久野 津久野上新田 津南町 浦佐
海士ケ島新田 深志１丁目 湯沢町 滝谷 田尻 田崎 白川村 白馬村 百町
矢馳字下矢馳 石打 稲荷町２丁目 立科町 美咲町 羽黒町川代字東増川山 羽黒町川代字美野和 羽黒町後田字下田元 羽黒町手向字執行坂
羽黒町手向字羽黒山 舞子 芹田 若葉町 茅野市 茗荷沢新田 荒金 藤浪１丁目 藤浪２丁目
藤浪３丁目 西本町１丁目 覚岸寺字水上 諏訪市 越沢字高ノ沢 軽井沢町 野口 野沢温泉村 長和町
長崎 関 青島 飛騨市 飯山市 高山市 高山３丁目 高島 高柳１丁目
高柳２丁目 高田町６丁目 魚沼市 鶴岡市 黒川字久保 鼠ヶ関字中道 鼠ヶ関字興屋
""".split()
)


def check(data, writing=False):
    """Close the public text vocabulary, including every key and locality, after review."""
    keys = (
        set(
            """status calibration towns rows dem1a_gaps primary by_pref fit flag majors region stations stats
        annual_cm cell id mesh_cm pref residual_cm base_m base_mesh_cm lifts osm top_m band basis eligible method
        n_major se threshold mad_cm median_cm n assemblies connectors farm first_stops lots outside_or_multipart
        p1_lots seeds terrain_passes town unmeasured windows source_unavailable way geometry type coordinates
        median_m p25_m max_steep_m passed area_m2 through 所在 地番""".split()
        )
        | ROW_KEYS
        | STOPS
    )
    keys.update(CODES + list(PREFS) + [f"G{i}" for i in range(9)])
    labels = (
        STOPS
        | PLACES
        | {
            PENDING,
            "Hokuriku-Shinetsu",
            "A-snowbelt",
            "base+ski-through",
            "mesh_cm",
            "v2",
            "v1 (insufficient operator reference)",
            "ok",
            "bias",
            "uncalibrated",
            "DEM1A",
            "DEM5A",
            "seed",
            "hold",
            "strict",
            "Polygon",
            "MultiPolygon",
            "none",
            "notice",
            "unknown",
            "blocked",
            "permit",
            "pass",
            "fail",
            "marginal",
        }
    )

    def inspect(obj):
        if isinstance(obj, dict):
            if set(obj) - keys:
                raise ValueError("unexpected snowbelt field")
            for v in obj.values():
                inspect(v)
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                inspect(item)
        elif isinstance(obj, str):
            if obj not in labels and not re.fullmatch(
                r"[0-9０-９]+(?:[-－の][0-9０-９]+)*|[a-f0-9]{64}|17/\d+/\d+", obj
            ):
                raise ValueError("review snowbelt public label")
        elif obj is not None and type(obj) not in (int, float, bool):
            raise ValueError("unexpected snowbelt data")

    # Validate generated captions by reconstruction, never permit free text.
    inspect({k: v for k, v in data.items() if k not in ("discretion_margin_m", "discretion_cards")})
    if data.get("discretion_margin_m") != DISCRETION_MARGIN_M or data.get(
        "discretion_cards"
    ) != discretion_cards(data["rows"]):
        raise ValueError("snowbelt discretion")
    if (
        set(data)
        != {
            "status",
            "calibration",
            "towns",
            "rows",
            "dem1a_gaps",
            "primary",
            "discretion_margin_m",
            "discretion_cards",
        }
        or set(data["towns"]) != set(CODES)
        or data["status"] != PENDING
    ):
        raise ValueError("snowbelt coverage")
    stops = defaultdict(Counter)
    used = set()
    for r in data["rows"]:
        code = r["code"]
        if (
            set(r) != ROW_KEYS
            or r["first_stop"] not in STOPS
            or r["origin"] != "A-snowbelt"
            or r["registry"] != {"status": "hold"}
            or r["base_status"] != PENDING
            or r["key"] != fingerprint(code, r["parcels"])
            or not 1 <= len(r["parcels"]) <= 6
            or r["p1_candidate"] != (r["first_stop"] == "pending")
            or r["p1_candidate"]
            and (r["provisional_dem"] or r["lane"] != "strict")
        ):
            raise ValueError("snowbelt row")
        stops[code][r["first_stop"]] += 1
        for p in r["parcels"]:
            if (
                p["所在"] not in PLACES
                or set(p) != {"所在", "地番", "geometry", "area_m2", "through"}
                or not re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", p["地番"])
            ):
                raise ValueError("snowbelt parcel")
            key = (r["lane"], code, p["所在"], p["地番"])
            if not p["through"]:
                if key in used:
                    raise ValueError("repeated base")
                used.add(key)
    for code, t in data["towns"].items():
        if t["unmeasured"] or t["assemblies"] != sum(stops[code].values()) or t["first_stops"] != stops[code]:
            raise ValueError("snowbelt funnel")
    if not writing and PACKET.read_text() != packet(data["rows"]):
        raise ValueError("unexpected registry packet")


def main():
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    command, *args = sys.argv[1:]
    if command == "sources":
        if args == ["--pin"]:
            pin_sources()
        else:
            sources()
    elif command == "calibrate":
        validate_sources()
        if not (CACHE / "chubu.ski").exists():
            osm("chubu")
        calibration()
    elif command == "seeds":
        validate_sources()
        for name in ("chubu", "tohoku"):
            if not (CACHE / (name + ".ski")).exists():
                osm(name)
            roads(name)
        for pref in PREFS:
            seeds(pref)
    elif command == "scan":
        scan(*args)
    elif command == "publish":
        publish()
    else:
        raise SystemExit("sources [--pin] | calibrate | seeds | scan CODE | publish")


if __name__ == "__main__":
    main()
