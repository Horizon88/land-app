"""Parcel-gap diagnostics. Raw archives and intermediate geometry stay in private caches."""

import argparse
import csv
import hashlib
import io
import os
import re
import subprocess
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import shapely as sh
import snowrecon_honshu_corridors as c

ROOT = Path(os.getenv("GAP_CACHE", ".scan/gaps"))
NORTH = Path(os.getenv("NORTH_CACHE", "/tmp/hr2"))
OUT = Path("docs/snowrecon_honshu_mojgaps.json")
PINS = Path("scripts/snowrecon_honshu_mojgaps_sources.json")
read, save = c.read, c.save
ESTAT = "https://www.e-stat.go.jp/gis/statmap-search/data?dlserveyId=A002005212020&code={}&coordSys=1&format=shape&downloadType=5&datum=2011"
EXTRA = ("02201", "03213")
P2 = Path(os.getenv("P2_CACHE", "/tmp/p2b"))


def south(code):
    return code[:2] not in ("02", "03", "05")


def dirs(code):
    return (c.DIR, c.WORK) if south(code) else (NORTH / "source", NORTH / "committed-work")


def source():
    return read(c.OUT)["corridors"] + read(ROOT / "b.json")["corridors"]


def norm(s):
    return re.sub(r"^(?:大字|字)", "", s or "").strip().replace("ヶ", "ケ")


def districts(code):
    import pyogrio

    _, _, wkb, cols = pyogrio.raw.read(ROOT / (code + ".zip"), columns=["S_NAME"], encoding="CP932")
    return [(s or "", g) for s, g in zip(cols[0], sh.from_wkb(wkb)) if g is not None]


def sheets(code):
    path = next((P2 if code in EXTRA else dirs(code)[0]).glob(code + "-*-2026.zip"))
    with zipfile.ZipFile(path) as archive:
        for x in c.belt.swarm.sheets(archive):
            yield hashlib.sha256(x).hexdigest(), x


def inventory(code):
    target = ROOT / (code + ".index")
    if target.exists():
        return
    public = []
    arbitrary = defaultdict(set)
    for key, x in sheets(code):
        m = re.search("<座標系>公共座標([0-9]+)系".encode(), x)
        if not m:
            if "<座標系>任意".encode() not in x:
                continue
            for part in x.split("<筆 ".encode())[1:]:
                name = re.search("<大字名>([^<]+)".encode(), part)
                if not name:
                    continue
                label = name[1].decode()
                nums = arbitrary[label]
                n = re.search(b"<" + "地番".encode() + b">([0-9]+(?:-[0-9]+)*)<", part)
                if n:
                    nums.add(n[1].decode())
            continue
        names = Counter(t.decode() for t in re.findall("<大字名>([^<]+)".encode(), x))
        xs = list(map(float, re.findall(b"<zmn:X>([^<]+)", x)))
        ys = list(map(float, re.findall(b"<zmn:Y>([^<]+)", x)))
        if not xs or not ys:
            continue
        bounds = c.belt.swarm.src.projection(int(m[1])).transform_bounds(min(ys), min(xs), max(ys), max(xs))
        public.append([key, bounds, list(names), bool(re.search("<地番>[^<]*(?:道|水|川)".encode(), x))])
    save(target, dict(public=public, arbitrary={k: sorted(v) for k, v in arbitrary.items()}))
    print(code, len(public), len(arbitrary), flush=True)


def sites():
    ways = read("scripts/snowrecon_honshu_swarm_a_lifts.json")
    for site in read("docs/snowrecon_honshu_swarm_a.json")["sites"]:
        pid = site["id"]
        if pid.startswith("HON"):
            lines = [
                line
                for f in read("docs/snowrecon_lifts/" + pid + ".geojson")["features"]
                for line in f["geometry"]["coordinates"]
            ]
        else:
            lines = [ways[str(i)] for i in site["osm_ids"] or []]
        yield site, lines


def pixel(pt, z):
    lon, lat = pt
    return int((lon + 180) / 360 * 2 ** (z + 8)), int(
        (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) * 2 ** (z + 7)
    )


def endpoint(pt):
    for z in (15, 14):
        x, y = pixel(pt, z)
        key = z, x // 256, y // 256
        name = c.acquire(key)
        h = c.load_tile(key)[y % 256, x % 256]
        if np.isfinite(h):
            return float(h), name
    return None, None


def endpoints():
    from concurrent.futures import ThreadPoolExecutor

    pts = sorted({tuple(l[i]) for s, lines in sites() for l in lines for i in (0, -1)})
    for z in (15, 14):
        keys = sorted({(z, x // 256, y // 256) for x, y in (pixel(p, z) for p in pts)})
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(c.acquire, keys))
    print(len(pts), flush=True)


def strip_polygons(x):
    """Read just road/water surfaces. Preserve orientation and holes, never infer missing vertices."""
    points = {}

    def coords(b):
        return [(float(y), float(t)) for t, y in re.findall(rb"<zmn:X>([^<]+)</zmn:X>\s*<zmn:Y>([^<]+)", b)]

    for part in x.split(b'<zmn:GM_Point id="')[1:]:
        p = coords(part.split(b"</zmn:GM_Point>", 1)[0])
        if p:
            points[part.split(b'"', 1)[0]] = p[0]
    refs = {}
    for part in x.split("<筆 ".encode())[1:]:
        part = part.split("</筆>".encode(), 1)[0]
        if not re.search("<地番>(?:道|水|川|公道|用水|道路)".encode(), part):
            continue
        m = re.search('<形状 idref="([^"]+)'.encode(), part)
        if m:
            name = re.search("<大字名>([^<]+)".encode(), part)
            refs[m[1]] = name[1].decode() if name else ""
    if not refs:
        return
    faces = {}
    for part in x.split(b'<zmn:GM_Surface id="')[1:]:
        k = part.split(b'"', 1)[0]
        if k in refs:
            faces[k] = [
                re.findall(rb'generator idref="([^"]+)', r)
                for r in re.findall(
                    rb"<zmn:GM_Ring>(.*?)</zmn:GM_Ring>", part.split(b"</zmn:GM_Surface>", 1)[0], re.S
                )
            ]
    curves = {}
    reverse = {}
    for part in x.split(b'<zmn:GM_Curve id="')[1:]:
        k = part.split(b'"', 1)[0]
        b = part.split(b"</zmn:GM_Curve>", 1)[0]
        if b"orientation>-<" in b:
            reverse[k] = re.search(rb'primitive idref="([^"]+)', b)[1]
        else:
            curves[k] = b

    def line(k):
        v = curves[reverse.get(k, k)]
        if b"GM_PointRef.point" in v:
            a = []
            for col in v.split(b"<zmn:GM_PointArray.column>")[1:]:
                m = re.search(rb'GM_PointRef.point idref="([^"]+)', col)
                a.extend([points[m[1]]] if m else coords(col))
        else:
            a = coords(v)
        return a[::-1] if k in reverse else a

    for k, rings in faces.items():
        polygon = []
        for ring in rings:
            a = []
            for i in ring:
                b = line(i)
                if a and a[-1] != b[0]:
                    raise ValueError("disconnected strip")
                a.extend(b[1:] if a else b)
            if len(a) >= 4 and a[0] == a[-1]:
                polygon.append(a)
        if polygon:
            g = sh.Polygon(polygon[0], polygon[1:])
            if not g.is_valid:
                g = g.buffer(0)
            if not g.is_empty:
                yield refs[k], g


def controls(code):
    target = ROOT / (code + ".controls")
    if target.exists():
        return
    idx = read(ROOT / (code + ".index"))
    lows = [r["low"] for r in source() if r["code"] == code and r["first_stop"] == "no_low_lot"]
    sample = set(sorted(k for p in ROOT.glob(code[:2] + "???.index") for k, *_ in read(p)["public"])[:200])
    keys = {
        k
        for k, b, n, s in idx["public"]
        if s and (k in sample or any(sh.box(*b).covers(sh.Point(pt)) for pt in lows))
    }
    found = []
    samples = {}
    for k, x in sheets(code):
        if k not in keys:
            continue
        zone = int(re.search("<座標系>公共座標([0-9]+)系".encode(), x)[1])
        tr = c.belt.swarm.src.projection(zone)
        test = [sh.Point(tr.transform(*p, direction="INVERSE")) for p in lows]
        best = 0
        for name, g in strip_polygons(x):
            for i, p in enumerate(test):
                if g.covers(p):
                    found.append(lows[i])
            if k not in sample or g.length <= best or not name:
                continue
            # Sample a narrow strip along its medial axis using internal Voronoi ridges.
            part = max(sh.get_parts(g), key=lambda z: z.area)
            if part.geom_type != "Polygon" or part.length < 30:
                continue
            n = min(512, max(32, int(part.length / 3)))
            edge = sh.line_interpolate_point(part.exterior, np.arange(n) / n, normalized=True)
            edges = sh.get_parts(sh.voronoi_polygons(sh.MultiPoint(edge), only_edges=True))
            pts = sh.line_interpolate_point(edges, 0.5, normalized=True)
            pts = pts[sh.contains(part, pts)]
            if len(pts) < 8:
                continue
            xy = sh.get_coordinates(pts)
            xy = xy[np.lexsort((xy[:, 1], xy[:, 0]))][:: max(1, len(pts) // 96)]
            samples[k] = [name, zone, xy.tolist()]
            best = g.length
    save(target, dict(strips=found, samples=samples))
    print(code, len(found), len(samples), flush=True)


def near_points(points, low):
    crs = c.core.local_crs(sh.Point(low))
    local = c.core.to_metres(points, crs)
    return sh.distance(local, c.core.to_metres(sh.Point(low), crs))


def replay(seeds):
    """Re-run numbered paths, accepting only actual pixels within the shift limits."""
    from unittest.mock import patch

    output = []
    for code in sorted({r["code"] for r in seeds}):
        directory, work = dirs(code)
        with patch.object(c, "DIR", directory), patch.object(c.belt, "CACHE", directory):
            c.coarse.cache_clear()
            c.screen_tile.cache_clear()
            paths = {tuple(p["low"]): p for p in read(work / (code + ".paths"))}
            labels, tree = c.lots(code)
            for row in seeds:
                if row["code"] != code:
                    continue
                old = row["low"]
                pixels = np.array(paths[tuple(old)]["pixels"])
                points = sh.points(*c.xy((pixels[:, 0] + 0.5) / 256, (pixels[:, 1] + 0.5) / 256))
                record = dict(code=code, low=old, covers=[], near=None)
                low = row.get("new_low", old)
                if row.get("first_stop") == "no_low_lot" or low != old:
                    # This bounding box strictly contains the 50 m metric disc in Honshu.
                    take = np.flatnonzero(sh.dwithin(points, sh.Point(old), 0.001))
                    dist = near_points(points[take], old)
                    take = take[dist <= 50]
                    hits = tree.query(points[take], predicate="within")[0]
                    if hits.size:

                        def height(i):
                            x, y = pixels[i]
                            return float(c.screen_tile(x // 256, y // 256)[y % 256, x % 256])

                        (start,) = np.flatnonzero(sh.equals(points, sh.Point(old)))
                        chosen = min(take[hits], key=lambda i: (height(i), int(i)))
                        record["near"] = dict(
                            new_low=list(points[chosen].coords[0]),
                            distance_m=float(near_points(points[[chosen]], old)[0]),
                            loss_m=height(chosen) - height(start),
                        )
                    if low != old and (
                        not record["near"]
                        or low != record["near"]["new_low"]
                        or not 0 <= record["near"]["loss_m"] <= 5
                    ):
                        raise ValueError("invalid shifted seed")
                covers, stop = c.cover_ids(points, pixels, low, tree, alternatives=True, shifted=low != old)
                for ids in covers or []:
                    parts = [labels[i] for i in ids]
                    record["covers"].append(dict(key=c.belt.fingerprint(code, parts), lots=parts, ids=ids))
                if row.get("covered") and row["key"] not in {p["key"] for p in record["covers"]}:
                    raise ValueError("lost baseline cover")
                record["first_stop"] = stop
                output.append(record)
    return output


def rerun(code):
    f = ROOT / (code + ".beam")
    if not f.exists():
        results = replay([r for r in source() if r["code"] == code])
        save(f, results)
        print(code, len(results), sum(len(r["covers"]) for r in results), flush=True)


GSI = "https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/14/{}/{}.pbf"


def district_shapes(code):
    groups = defaultdict(list)
    for name, geom in districts(code):
        if norm(name):
            groups[norm(name)].append(geom)
    return {name: sh.union_all(gs) for name, gs in groups.items()}


def tile(g):
    x, y = pixel(g.representative_point().coords[0], 14)
    return x // 256, y // 256


def vector(key):
    path = ROOT / ("%s-%s.pbf" % key)
    if not path.exists():
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "--max-time", "60", GSI.format(*key), "-o", str(path)], check=True
        )
    return path


def fetch_vectors():
    from concurrent.futures import ThreadPoolExecutor

    keys = {
        tuple(map(int, Path(name).stem.split("-")))
        for name in read(PINS)["sha256"]
        if re.fullmatch(r"[0-9]+-[0-9]+[.]pbf", name)
    }
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(vector, sorted(keys)))


def resorts():
    result = []
    tb = read("data/snowrecon_tbar.json")
    for site, lines in sites():
        pid = site["id"]
        t = tb.get(pid, {})
        r = dict(
            site=pid,
            code=site["code"],
            tbar_ok=t.get("tbar_ok"),
            tbar_reason=t.get("tbar_reason"),
            covers=[],
            low=None,
            low_m=None,
        )
        result.append(r)
        if not lines:
            r["first_stop"] = "no_lift_line"
            continue
        ends = [(endpoint(line[i])[0], line[i], j) for j, line in enumerate(lines) for i in (0, -1)]
        if any(h is None for h, p, i in ends):
            r["first_stop"] = "endpoint_dem_gap"
            continue
        h, pt, j = min(ends)
        r.update(low=pt, low_m=h, line_index=j)
        gs = np.array([sh.geometry.shape(p["geometry"]) for p in site["lots"]], dtype=object)
        if not len(gs) or not sh.contains(gs, sh.Point(pt)).any():
            r["first_stop"] = "no_station_lot"
            continue
        crs = c.core.local_crs(sh.Point(pt))
        metric = c.core.to_metres(gs, crs)
        line = c.core.to_metres(sh.LineString(lines[j]), crs)
        hits = sh.length(sh.intersection(sh.buffer(metric, 10), line))
        ok = (hits > 0) & (sh.area(metric) >= 1000)
        starts = np.flatnonzero(ok & sh.contains(gs, sh.Point(pt)))

        def complete(path):
            return sh.union_all(metric[list(path)]).buffer(10).covers(line)

        paths = c.beam_paths(starts, c.belt.links(gs, metric), ok, hits, complete)
        for path in paths:
            lots = [site["lots"][i] for i in path]
            labels = [{k: p[k] for k in ("所在", "地番")} for p in lots]
            stop = next(
                (s for key, s in [("kokuyu", "national"), ("farm", "farm")] if any(p[key] for p in lots)), None
            )
            if not stop and lots[0]["hoan"]:
                stop = "protected_base"
            r["covers"].append(dict(key=c.belt.fingerprint(site["code"], labels), lots=labels, first_stop=stop))
        r["first_stop"] = None if paths else "no_lift_cover"
    save(ROOT / "resorts.json", result)
    print(Counter(r["first_stop"] for r in result), flush=True)


def screen(code, entries, fetch):
    from unittest.mock import patch

    directory, _ = dirs(code)
    keys = {p["key"]: p for p in entries}
    spans = []
    with patch.object(c, "DIR", directory), patch.object(c.belt, "CACHE", directory), patch.object(
        c.belt, "CODES", sorted(set(c.belt.CODES) | {r["code"] for r in source()})
    ):
        labels, tree = c.lots(code)
        lookup = {(p["所在"], p["地番"]): i for i, p in enumerate(labels)}
        for k, p in keys.items():
            ids = [lookup[x["所在"], x["地番"]] for x in p["lots"]]
            row, stop = c.check_lots(code, labels, tree, ids)
            p["first_stop"] = stop
            if row:
                row.update(
                    geometry_basis="public",
                    origin="mojgaps",
                    site=p.get("site"),
                    stage="resort" if p.get("site") else "corridor",
                )
                spans.append(row)
    if spans:
        if fetch:
            c.fetch_final(spans)

        def depths(cells, edition):
            c.climate.CACHE = directory
            hashes = {p.name[7:11]: c.digest(p) for p in directory.glob(edition + "_*.zip")}
            if {k[:4] for k in cells} - hashes.keys():
                raise ValueError("snow gap")
            return c.climate.load_mesh(cells, hashes, source=edition)

        with patch.object(c.belt, "depth_table", depths), patch.object(
            c.belt, "road_index", lambda code: road_index(directory, code)
        ):
            c.evaluate(spans)
        for r in spans:
            keys[r["key"]]["first_stop"] = r["first_stop"]
    return dict(stops={k: p["first_stop"] for k, p in keys.items()}, rows=spans)


def road_index(directory, code):
    with (directory / (code + ".road")).open() as f:
        return sh.STRtree(sh.from_geojson(['{"type":"LineString","coordinates":' + s + "}" for s in f]))


def gates(code, fetch=False):
    target = ROOT / (code + ".gates")
    candidates = []
    for r in read(ROOT / "resorts.json"):
        if r["code"] == code:
            candidates.extend(dict(p, site=r["site"]) for p in r["covers"] if not p["first_stop"])
    f = ROOT / (code + ".beam")
    if f.exists():
        candidates.extend(p for r in read(f) for p in r["covers"])
    if not candidates:
        return
    if target.exists() and set(read(target)["stops"]) == {p["key"] for p in candidates}:
        return
    result = screen(code, candidates, fetch)
    save(target, result)
    print(code, Counter(result["stops"].values()), flush=True)


def fit(local, anchors, centre):
    """Blind ICP on centred strip midpoints. Fit a similarity first, then a bounded affine fallback."""
    from scipy.spatial import cKDTree

    tree = cKDTree(anchors)
    pred = local + centre
    best = None
    for affine in (False, True):
        for _ in range(12):
            d, idx = tree.query(pred)
            keep = d <= np.quantile(d, 0.85)
            a = local[keep]
            b = anchors[idx[keep]]
            if len(np.unique(idx[keep])) < 3:
                break
            x = a - a.mean(0)
            y = b - b.mean(0)
            if affine:
                mat = np.linalg.lstsq(x, y, rcond=None)[0]
            else:
                u, s, v = np.linalg.svd(x.T @ y)
                mat = (u @ v) * s.sum() / np.sum(x * x)
            if np.linalg.det(mat) <= 0 or np.max(np.abs(np.linalg.svd(mat, compute_uv=False) - 1)) > 0.25:
                break
            updated = (local - a.mean(0)) @ mat + b.mean(0)
            err = float(np.sqrt(np.mean(tree.query(updated)[0] ** 2)))
            if best is None or err < best[0]:
                best = (err, updated)
            if np.max(np.abs(updated - pred)) < 0.001:
                break
            pred = updated
        if best and best[0] <= 5:
            break
    return best[1] if best else None


def map_lines(key, fetch):
    import mapbox_vector_tile

    x, y = key
    path = ROOT / ("%s-%s.pbf" % key)
    if fetch:
        vector(key)
    layers = mapbox_vector_tile.decode(path.read_bytes(), default_options={"y_coord_down": True})
    lines = []
    for name in ("RdCL", "RvrCL", "RdEdg", "WL"):
        if name not in layers:
            continue
        layer = layers[name]

        def lonlat(a):
            return np.column_stack(c.xy(x + a[:, 0] / layer["extent"], y + a[:, 1] / layer["extent"], 14))

        for f in layer["features"]:
            g = sh.geometry.shape(f["geometry"])
            if "LineString" in g.geom_type:
                lines.append(sh.transform(g, lonlat))
    return lines


def validate_town(code, fetch):
    target = ROOT / (code + ".errors")
    if target.exists():
        return
    shapes = district_shapes(code)
    roads = road_index(ROOT if code in EXTRA else dirs(code)[0], code)
    samples = read(ROOT / (code + ".controls"))["samples"]
    errors = {}
    cache = {}
    for k, (name, zone, pts) in samples.items():
        boundary = shapes.get(norm(name))
        if boundary is None:
            continue
        key = tile(boundary)
        ref = (name, zone)
        if ref not in cache:
            lines = map_lines(key, fetch)
            lines.extend(roads.geometries[roads.query(boundary, predicate="intersects")])
            if not lines:
                continue
            clipped = sh.intersection(np.array(lines, dtype=object), boundary)
            geom = c.core.to_metres(clipped, 6668 + zone)
            coords = sh.get_coordinates(sh.segmentize(geom, 5))
            centre = np.array(c.core.to_metres(boundary.representative_point(), 6668 + zone).coords[0])
            cache[ref] = coords, centre
        coords, centre = cache[ref]
        if len(coords) < 3:
            continue
        true = np.asarray(pts)
        predicted = fit(true - true.mean(0), coords, centre)
        if predicted is not None:
            errors[k] = float(np.sqrt(np.mean(np.sum((predicted - true) ** 2, axis=1))))
    save(target, errors)
    print(code, len(samples), len(errors), flush=True)


def extra_roads():
    from itertools import islice

    windows = {code: sh.box(*sh.total_bounds([g for _, g in districts(code)])).buffer(0.03) for code in EXTRA}
    from contextlib import ExitStack

    with ExitStack() as stack:
        outputs = {code: stack.enter_context((ROOT / (code + ".road")).open("w")) for code in EXTRA}
        with (NORTH / "source/tohoku.roads").open() as f:
            while True:
                lines = list(islice(f, 10000))
                if not lines:
                    break
                tree = sh.STRtree(
                    sh.from_geojson(['{"type":"LineString","coordinates":' + s + "}" for s in lines])
                )
                for code, g in windows.items():
                    outputs[code].writelines(lines[i] for i in sorted(tree.query(g)))


def classify(row, strip, arbitrary, public):
    if strip and row["near"]:
        return "a"
    if arbitrary:
        return "b"
    if public:
        return "c"
    return "d"


def diagnose():
    gaps = []
    requests = defaultdict(dict)
    for path in sorted(ROOT.glob("?????.beam")):
        code = path.stem
        d = read(ROOT / (code + ".index"))
        shapes = districts(code)
        strip = read(ROOT / (code + ".controls"))["strips"]
        for r in read(path):
            if r["first_stop"] != "no_low_lot":
                continue
            pt = sh.Point(r["low"])
            names = sorted({s for s, g in shapes if g.covers(pt) and s})

            # An e-Stat district can be split into numbered chome or smaller aza.
            def match(label):
                return any(
                    norm(label)
                    and (
                        norm(s) == norm(label)
                        or (
                            label.startswith("大字")
                            and s.startswith("大字")
                            and norm(s).startswith(norm(label))
                        )
                        or norm(s).startswith(norm(label) + "字")
                        or re.fullmatch(re.escape(norm(label)) + "[０-９一二三四五六七八九十]+丁目", norm(s))
                    )
                    for s in names
                )

            arb = sorted(s for s in d["arbitrary"] if match(s))
            public = any(sh.box(*b).covers(pt) for _, b, _, _ in d["public"])
            on_strip = r["low"] in strip
            public_name = any(match(s) for _, _, labels, _ in d["public"] for s in labels)
            category = classify(r, on_strip, arb, public or public_name)
            gaps.append(
                dict(
                    code=code,
                    low=r["low"],
                    districts=names,
                    arbitrary=arb,
                    public_envelope=public,
                    public_district=public_name,
                    on_strip=on_strip,
                    near=r["near"],
                    category=category,
                )
            )
            if category == "b":
                for label in arb:
                    requests[code][label] = d["arbitrary"][label]
    save(ROOT / "diagnosis.json", dict(gaps=gaps, requests=requests))
    print(Counter(r["category"] for r in gaps), flush=True)


def holdout():
    results = {}
    for pref in sorted({r["code"][:2] for r in source()}):
        files = sorted(ROOT.glob(pref + "???.index"))
        selected = sorted(k for f in files for k, *_ in read(f)["public"])[:200]
        errors = {k: v for f in files for k, v in read(f.with_suffix(".errors")).items() if k in selected}
        measured = [errors[k] for k in selected if k in errors]
        median, p90 = map(float, np.percentile(measured, [50, 90])) if measured else (None, None)
        results[pref] = dict(
            selected=len(selected),
            fitted=len(measured),
            unplaced=len(selected) - len(measured),
            median_rms_m=median,
            p90_rms_m=p90,
            accepted=median is not None and median <= 5 and p90 <= 15,
        )
    return results


def shift():
    data = read(ROOT / "diagnosis.json")["gaps"]
    eligible = [r for r in data if r["category"] == "a"]
    if len(eligible) * 10 < len(data):
        return []
    seeds = [
        dict(code=r["code"], low=r["low"], new_low=r["near"]["new_low"])
        for r in eligible
        if 0 <= r["near"]["loss_m"] <= 5
    ]
    return replay(seeds)


def packet(data):
    stream = io.StringIO()
    w = csv.writer(stream, lineterminator="\n")
    w.writerow(["所在", "地番", "code", "lane", "area_m2", "geometry_basis", "checks"])
    for row in data["rows"]:
        if row["tier"] not in ("pass", "discretion", "georef_hold"):
            continue
        for p in row["parcels"]:
            w.writerow(
                [
                    p["所在"],
                    p["地番"],
                    row["code"],
                    row["lane"],
                    p["area_m2"],
                    row["geometry_basis"],
                    "地積測量図 / 公図",
                ]
            )
    return stream.getvalue()


def assemble():
    diagnosis = read(ROOT / "diagnosis.json")
    gaps = diagnosis["gaps"]
    stats = holdout()
    if any(p["accepted"] for p in stats.values()):
        raise ValueError("review newly qualifying fit before publication")
    if shift():
        raise ValueError("re-evaluate shifted assemblies before publication")
    counts = Counter(r["category"] for r in gaps)
    towns = {
        code: dict(Counter(r["category"] for r in gaps if r["code"] == code))
        for code in sorted({r["code"] for r in source()})
    }
    gates = [read(f) for f in sorted(ROOT.glob("?????.gates"))]
    stops = {k: v for g in gates for k, v in g["stops"].items()}
    rows = [r for g in gates for r in g["rows"]]
    # Reapply current eligibility gates even when measurements came from a previous cache.
    for row in rows:
        c.adjudicate(row)
        stops[row["key"]] = row["first_stop"]
    by_low = {(r["code"], *r["low"]): r for f in sorted(ROOT.glob("?????.beam")) for r in read(f)}
    corridors = []
    for row in source():
        r = by_low[(row["code"], *row["low"])]
        covers = [dict(key=p["key"], lots=p["lots"], first_stop=stops[p["key"]]) for p in r["covers"]]
        if row.get("key") and row["key"] not in {x["key"] for x in covers}:
            raise ValueError("missing baseline")
        corridors.append(
            dict(
                code=r["code"],
                low=r["low"],
                baseline=row.get("key"),
                cover_count=len(covers),
                covers=covers,
                first_stop=r["first_stop"],
            )
        )
    sites = read(ROOT / "resorts.json")
    for site in sites:
        for p in site["covers"]:
            if not p["first_stop"]:
                p["first_stop"] = stops[p["key"]]
        if site["covers"]:
            site["first_stop"] = site["covers"][0]["first_stop"]
    return dict(
        status="pending acceptance",
        registry="hold",
        counts=counts,
        towns=towns,
        shift="skipped_under_10_percent",
        holdout=stats,
        corridors=corridors,
        resorts=sites,
        rows=rows,
        **diagnosis
    )


def referenced():
    """Use the immutable north inventory without writing to another builder's cache."""
    for file in [c.belt.SOURCES, c.PINS, ROOT / "bpins.json", ROOT / "b.json", ROOT / "p2.json"]:
        yield file, None
    for name, info in read(c.belt.SOURCES).items():
        yield c.DIR / name, info["sha256"]
    for name, h in read(c.PINS)["tiles"].items():
        yield c.DIR / name, h
    north = read(ROOT / "bpins.json")
    for group in ("archives", "lots", "mosaic"):
        for name, h in north[group].items():
            yield NORTH / "source" / name, h
    for code in EXTRA:
        archive = next(P2.glob(code + "-*-2026.zip"))
        yield archive, read(ROOT / "p2.json")[archive.name]["sha256"]


def extra_files():
    for f in sorted(ROOT.glob("?????.index")):
        code = f.stem
        for ext in [".zip", ".index", ".controls", ".errors"]:
            yield f.with_suffix(ext)
        if code in EXTRA:
            yield ROOT / (code + ".road")
            continue
        directory, work = dirs(code)
        for ext in (".lots", ".road"):
            yield directory / (code + ext)
        yield work / (code + ".paths")
        yield f.with_suffix(".beam")
    for f in sorted(ROOT.glob("?????.gates")):
        yield f
        for r in read(f)["rows"]:
            for name in r["tile_sha256"]:
                yield c.DIR / name
    yield ROOT / "diagnosis.json"
    yield ROOT / "resorts.json"
    yield NORTH / "source/tohoku.roads"
    yield from sorted(ROOT.glob("[0-9]*-[0-9]*.pbf"))
    for z in (14, 15):
        keys = {pixel(line[i], z) for _, lines in sites() for line in lines for i in (0, -1)}
        for x, y in sorted({(x // 256, y // 256) for x, y in keys}):
            yield c.DIR / c.tile_name((z, x, y))


def inventory_hashes():
    pins = {}
    for path, expected in referenced():
        h = c.digest(path)
        if expected and h != expected:
            raise ValueError(path.name)
        if not expected:
            pins[path.name] = h
    for path in extra_files():
        pins[path.name] = c.digest(path)
    return dict(
        sha256=pins,
        north_commit="d22f75a7dc53721b5ed4c52b81bbc1cde10b31f6",
        estat=ESTAT,
        gsi=GSI,
        base=[
            str(c.belt.SOURCES),
            str(c.PINS),
            "scripts/snowrecon_honshu_corridors_b_sources.json",
            "scripts/snowrecon_iwate_p2_sources.json",
        ],
    )


PACKET = OUT.with_name(OUT.stem + "_packet.csv")
REVIEWED = "16892451c97b30bf6dc663cdca586216ccc6a1a9abe8596733301889f63510e6"


def check(data, writing=False):
    # Check positive tiers independently of the reviewed payload hash.
    for row in data["rows"]:
        if row.get("tier") in ("pass", "discretion"):
            if (
                row.get("snow_status") != "pass"
                or row.get("gates", {}).get("G7") is not True
                or any(row.get(field) != "pass" for field in c.SNOW_FIELDS)
            ):
                raise ValueError("unverified snow on positive tier")
            replay = dict(row, gates=row["gates"].copy())
            c.adjudicate(replay)
            if replay != row:
                raise ValueError("unsupported positive tier")
    # Bind all nested fields and free text to the reviewed geometry-only release.
    if hashlib.sha256(c.belt.encode(data).encode()).hexdigest() != REVIEWED:
        raise ValueError("unreviewed parcel geometry release")
    gaps = data["gaps"]
    counts = Counter(r["category"] for r in gaps)
    if (
        set(counts) - set("abcd")
        or len({(r["code"], *r["low"]) for r in gaps}) != 408
        or counts != data["counts"]
    ):
        raise ValueError("gap accounting")
    for r in gaps:
        if r["category"] == "a" and (not r["on_strip"] or not r["near"] or r["near"]["distance_m"] > 50):
            raise ValueError("strip")
    for row in data["rows"]:
        if (
            row["registry"] != {"status": "hold"}
            or row["tier"] not in (*c.TIERS, "georef_hold")
            or row["geometry_basis"] not in ("public", "shifted_low", "georef_approx")
        ):
            raise ValueError("tier")
        if not set(c.SNOW_FIELDS).issubset(row):
            raise ValueError("snow")
        if row["geometry_basis"] == "georef_approx" and row["tier"] != "georef_hold":
            raise ValueError("approximate")
    for r in data["corridors"] + data["resorts"]:
        if len(r["covers"]) > 8:
            raise ValueError("beam width")
        for p in r["covers"]:
            if not p["first_stop"] or c.belt.fingerprint(r["code"], p["lots"]) != p["key"]:
                raise ValueError("cover")
            if any(set(q) != {"所在", "地番"} for q in p["lots"]):
                raise ValueError("parcel fields")
    if not writing and PACKET.read_text() != packet(data):
        raise ValueError("packet")


def publish():
    if inventory_hashes() != read(PINS):
        raise ValueError("changed source or intermediate")
    data = assemble()
    check(data, writing=True)
    PACKET.write_text(packet(data))
    save(OUT, c.batch.inputs.stamped(str(OUT), data))
    print(data["counts"], len(data["rows"]), "rows")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["diagnose", "shift", "georef", "resorts", "publish"])
    parser.add_argument(
        "--acquire", action="store_true", help="retrieve missing e-Stat and GSI inputs during preparation"
    )
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True, parents=True)
    c.ALLOW_DOWNLOAD = args.acquire
    if args.stage == "publish":
        publish()
        return
    codes = sorted({r["code"] for r in source()})
    if args.stage == "diagnose":
        for code in codes + list(EXTRA):
            path = ROOT / (code + ".zip")
            if not path.exists() and args.acquire:
                subprocess.run(
                    ["curl", "-fsSL", "--retry", "3", ESTAT.format(code), "-o", str(path)], check=True
                )
            inventory(code)
        for code in codes + list(EXTRA):
            controls(code)
        for code in codes:
            rerun(code)
        diagnose()
    elif args.stage == "shift":
        save(ROOT / "shift.json", shift())
    elif args.stage == "georef":
        extra_roads()
        if args.acquire:
            fetch_vectors()
        for code in codes + list(EXTRA):
            validate_town(code, args.acquire)
        print(holdout())
    elif args.stage == "resorts":
        endpoints()
        resorts()
        for code in sorted(set(codes) | {s["code"] for s, _ in sites()}):
            gates(code, args.acquire)


if __name__ == "__main__":
    main()
