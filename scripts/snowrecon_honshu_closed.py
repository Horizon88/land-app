"""Parcel-first Honshu review. Site status never grants eligibility."""

import hashlib, json, os, shutil, zipfile, io, time
from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import shapely as sh
from pyproj import Geod, Transformer
from shapely.ops import transform
import snowrecon_honshu_corridors as corridor
from snowrecon_honshu_corridors import belt, climate
import snowrecon_honshu_order as order
import snowrecon_inputs as inputs

ROOT = inputs.ROOT
CACHE = Path(os.getenv("CLOSED_CACHE", Path.home() / ".cache/snowrecon/closed"))
OLD = Path.home() / ".cache/snowrecon/preserved-pr197-scan"
PREFS = "03 05 02 06 04 07 15 16 20 21".split()
PINS = ROOT / "scripts/snowrecon_honshu_closed_sources.json"
OUT = ROOT / "docs/snowrecon_honshu_closed.json"
GEOD = Geod(ellps="WGS84")
EQUAL = Transformer.from_crs(4326, 6933, always_xy=True).transform


def read(p):
    return json.loads((ROOT / p).read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(p, d):
    p.write_text(order.encode(d))


def distance(a, b):
    return GEOD.inv(*a, *b)[2]


def window(pt):
    return sh.Polygon([GEOD.fwd(*pt, i, 2000)[:2] for i in range(360)])


def sources():
    for f in order.extract(order.CACHE, True):
        p = f["properties"]
        prefs = [x.get("iso3166_2", "") for x in p.get("places", [])]
        valid = [c for c in PREFS if "JP-" + c in prefs]
        if valid and p.get("status") in ("abandoned", "disused"):
            yield dict(
                id=p["id"],
                name=p.get("name"),
                point=list(sh.geometry.shape(f["geometry"]).centroid.coords[0]),
                pref=valid[0],
                source="OpenSkiMap",
                status=p["status"],
            )
    for q, wkt, _, end in read("scripts/snowrecon_story_japan.json")["wikidata"]["rows"]:
        if end:
            yield dict(id=q, point=list(sh.from_wkt(wkt).coords[0]), source="Wikidata", end=end)
    for r in read("data/snowrecon_decks.json")["cards"]:
        if r["deck"] == "honshu":
            yield dict(id=r["snowrecon_id"], name=r["name"], point=[r["lon"], r["lat"]], source="HON")


def get(name, url):
    path = CACHE / name
    if path.exists():
        return
    for d in (OLD / "p1", OLD, Path("/tmp/hon62")):
        if (d / name).is_file():
            path.symlink_to((d / name).resolve())
            return
    import requests

    for delay in (0.05, 1, 4):
        if shutil.disk_usage(CACHE).free < 4 * 1024**3:
            raise RuntimeError("4 GiB disk guard")
        try:
            time.sleep(delay)
            r = requests.get(url, timeout=80)
            if name.endswith(".png") and r.status_code == 404:
                raw = b""
            else:
                r.raise_for_status()
                raw = r.content
                if name.endswith(".pbf"):
                    assert raw
                elif name.endswith(".png"):
                    assert raw.startswith(b"\x89PNG")
                else:
                    assert zipfile.is_zipfile(io.BytesIO(raw))
            path.write_bytes(raw)
            return
        except Exception as exc:
            err = exc
    print("missing", name, err, flush=True)


def downloads(points):
    for pref in PREFS + ["10"]:
        for base, folder in [("N03-20260101", "N03/N03-2026"), ("A13-15", "A13/A13-15")]:
            name = f"{base}_{pref}_GML.zip"
            yield name, belt.MLIT + folder + "/" + name
    for pt in points:
        g = window(pt)
        for c in sorted({c[:4] for c in corridor.cell_codes(g)}):
            name = f"G02-22_{c}-jgd_GML.zip"
            yield name, belt.MLIT + "G02/G02-22/" + name
        for x, y in belt.tiles(g, 15):
            yield corridor.tile_name((15, x, y)), corridor.lidar.dem.GSI.format(
                layer="dem5a_png", z=15, x=x, y=y
            )


def acquire(points):
    CACHE.mkdir(exist_ok=True, parents=True)
    jobs = dict(downloads(points))
    print(len(jobs), "inputs", flush=True)
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(lambda item: get(*item), jobs.items()))
    print("missing", sum(not (CACHE / n).is_file() for n in jobs))


def vector(name, suffix, columns=()):
    import pyogrio.raw

    path = CACHE / name
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(suffix + ".shp")]
    if not names:
        raise ValueError(name)
    for member in names:
        _, _, wkb, cols = pyogrio.raw.read(
            "/vsizip/" + str(path.resolve()) + "/" + member, columns=list(columns)
        )
        yield sh.from_wkb(wkb), cols


def inventory():
    raw = list(sources())
    for r in raw:
        r["towns"] = {}
    polygons = [window(r["point"]) for r in raw]
    for pref in PREFS + ["10"]:
        name = f"N03-20260101_{pref}_GML.zip"
        if not (CACHE / name).exists():
            raise FileNotFoundError(name)
        for gs, (names, codes) in vector(name, "", ["N03_004", "N03_007"]):
            tree = sh.STRtree(gs)
            for r, g in zip(raw, polygons):
                for i in tree.query(g, predicate="intersects"):
                    if not codes[i] or not codes[i].isdigit():
                        continue
                    r["towns"][codes[i]] = names[i]
                    if "pref" not in r and gs[i].covers(sh.Point(r["point"])):
                        r["pref"] = pref
    skip = [r for r in raw if r["source"] == "Wikidata" and r.get("pref") not in PREFS]
    items = [r for r in raw if r not in skip]
    assert all("pref" in r for r in items), [r["id"] for r in items if "pref" not in r]
    groups = []
    for r in sorted(items, key=lambda r: (r["source"] != "OpenSkiMap", r["id"])):
        hits = [s for s in groups if any(distance(a["point"], r["point"]) <= 1000 for a in s)]
        for s in hits:
            groups.remove(s)
        groups.append(sum(hits, []) + [r])
    index = order.area_index(order.extract(order.CACHE, True))
    import osmium

    (station,) = [
        (n.lon, n.lat)
        for n in osmium.FileProcessor(CACHE / "tohoku.pbf", osmium.osm.NODE).with_filter(
            osmium.filter.IdFilter([3647437876])
        )
    ]
    seeds = []
    for group in groups:
        first = group[0]
        pt = first["point"]
        op = order.containing(index, sh.Point(pt), sh.Point(pt))
        seeds.append(
            dict(
                id=first["id"],
                pref=first["pref"],
                point=pt,
                towns=first["towns"],
                sources=[{k: v for k, v in a.items() if k != "towns"} for a in group],
                operating=op,
                morioka_m=distance(pt, station),
            )
        )
    return dict(
        seeds=sorted(
            seeds,
            key=lambda s: (
                bool(s["operating"]),
                PREFS.index(s["pref"]) if s["pref"] in PREFS else 10,
                s["morioka_m"],
            ),
        ),
        outside=[a["id"] for a in skip],
        station=station,
    )


def snow(seeds):
    climate.CACHE = CACHE
    cells = {}
    for s in seeds:
        g = window(s["point"])
        cells[s["id"]] = sorted(c for c in corridor.cell_codes(g) if climate.mesh_cell(c).intersects(g))
    codes = set(sum(cells.values(), []))
    hashes = {tile: sha(CACHE / f"G02-22_{tile}-jgd_GML.zip") for tile in {c[:4] for c in codes}}
    for tile, h in hashes.items():
        assert read("scripts/snowrecon_g02_22.json")["sha256"].get(tile, h) == h
    d = climate.load_mesh(codes, hashes, source="G02-22")
    return {k: {c: d.get(c) for c in v} for k, v in cells.items()}


def forest(seeds):
    result = {s["id"]: {"08": [], "10": []} for s in seeds}
    for pref in PREFS + ["10"]:
        selected = [
            s for s in seeds if any(code.startswith(pref) for code in s["towns"]) or s["pref"] == pref
        ]
        if not selected:
            continue
        for kind in ("08", "10"):
            for gs, _ in vector(f"A13-15_{pref}_GML.zip", kind):
                tree = sh.STRtree(gs)
                for s in selected:
                    w = window(s["point"])
                    for i in tree.query(w):
                        g = sh.make_valid(gs[i]).intersection(w)
                        if g.area:
                            result[s["id"]][kind].append(g)
    out = {}
    for s in seeds:

        def area(g):
            return transform(EQUAL, g).area

        w = window(s["point"])
        out[s["id"]] = {}
        for k, v in result[s["id"]].items():
            union = sh.union_all(v)
            out[s["id"]][k] = 100 if union.covers(w) else 100 * area(union) / area(w)
    return out


def terrain(s, depths):
    corridor.DIR = CACHE
    pt = s["point"]
    w = window(pt)
    l, t, r, b = corridor.lidar.tile_bounds(w, 15)
    z = np.block([[corridor.load_tile((15, x, y)) for x in range(l, r + 1)] for y in range(t, b + 1)])
    x, _ = corridor.xy(l + (np.arange(z.shape[1]) + 0.5) / 256, t)
    _, y = corridor.xy(l, t + (np.arange(z.shape[0]) + 0.5) / 256)
    sh.prepare(w)
    mask = sh.contains_xy(w, x[None, :], y[:, None])
    z[~mask] = np.nan
    out = dict(valid_pixels=int(np.isfinite(z).sum()), window_pixels=int(mask.sum()))
    if not out["valid_pixels"]:
        return out
    i, j = np.unravel_index(np.nanargmin(z), z.shape)
    out.update(
        low=[float(x[j]), float(y[i])],
        minimum_m=float(z[i, j]),
        maximum_m=float(np.nanmax(z)),
        relief_m=float(np.nanmax(z)) - float(z[i, j]),
    )
    # Sample opposite endpoints of all 2 km lines through the seed, in 0.1 degree increments.
    a = np.arange(3600) / 10
    lon, lat, _ = GEOD.fwd(np.full_like(a, pt[0]), np.full_like(a, pt[1]), a, np.full_like(a, 1000))
    col = np.searchsorted(x, lon - (x[1] - x[0]) / 2)
    row = np.searchsorted(-y, -lat - (y[0] - y[1]) / 2)
    h = z[row, col]
    spans = np.roll(h, 1800) - h
    if np.isfinite(spans).any():
        k = np.nanargmax(spans)
        q = [float(lon[k]), float(lat[k])]
        cell = climate.mesh_code(*q[::-1])
        out.update(
            fall_line_low=q,
            fall_line_span_m=float(spans[k]),
            fall_line_cell=cell,
            fall_line_cm=depths[cell],
        )
    return out


def screen(data, depth, shares):
    result = []
    for s in data["seeds"]:
        k = s["id"]
        d = depth[k]
        mx = max((v for v in d.values() if v is not None), default=None)
        m = terrain(s, d)
        if mx is None:
            stop = "snow_gap"
        elif mx < 161.3:
            stop = "snow_window"
        elif not m["valid_pixels"]:
            stop = "dem_gap"
        elif m["relief_m"] < 150:
            stop = "relief_window"
        elif shares[k]["08"] >= 100:
            stop = "national_window"
        else:
            stop = None
        result.append(dict(id=k, maximum_cm=mx, a13_pct=shares[k], first_stop=stop, **m))
    return result


def archives():
    rows = (
        read("scripts/snowrecon_moj2026.json")
        + read("scripts/snowrecon_honshu_swarm_a_sources.json")
        + read("scripts/snowrecon_honshu_swarm_b_sources.json")["extra"]
    )
    for kind in ("iwate_p2", "honshu_snowbelt"):
        rows.extend(
            v
            for n, v in read("scripts/snowrecon_" + kind + "_sources.json").items()
            if n.endswith("-2026.zip")
        )
    return {Path(r["url"]).name[:5]: r for r in rows}


def towns(data, windows):
    return {
        k: v
        for s, w in zip(data["seeds"], windows)
        if not w["first_stop"]
        for k, v in s["towns"].items()
    }


def fetch_moj(codes, roots):
    import requests
    from urllib.parse import urlencode

    pins = archives()
    report = {}
    for c, town in sorted(codes.items()):
        row = pins.get(c)
        params = urlencode(dict(q=town + " 登記所備付地図", rows=100))
        url = (
            row["url"] if row else "https://www.geospatial.jp/ckan/api/3/action/package_search?" + params
        )
        paths = [d / Path(url).name for d in [CACHE, *roots]]
        path = next((p for p in paths if p.is_file()), None)
        if not path:
            try:
                resp = requests.get(url, timeout=30)
                if not row and resp.ok:
                    options = {
                        r["url"]
                        for x in resp.json()["result"]["results"]
                        for r in x["resources"]
                        if Path(r["url"]).name.startswith(c + "-") and r["url"].endswith("-2026.zip")
                    }
                    if len(options) != 1:
                        report[c] = dict(url=url, error="no_unique_resource")
                        continue
                    url = options.pop()
                    resp = requests.get(url, timeout=60)
                if not resp.ok:
                    report[c] = dict(url=url, error=str(resp.status_code))
                    continue
                if not zipfile.is_zipfile(io.BytesIO(resp.content)):
                    report[c] = dict(url=url, error="not_zip")
                    continue
                if shutil.disk_usage(CACHE).free - len(resp.content) < 4 * 1024**3:
                    raise RuntimeError("4 GiB guard")
                path = CACHE / Path(url).name
                path.write_bytes(resp.content)
            except (requests.RequestException, ValueError):
                report[c] = dict(url=url, error="unavailable")
                continue
        h = sha(path)
        if row and row["sha256"] != h:
            raise ValueError(c)
        target = CACHE / path.name
        if not target.exists():
            target.symlink_to(path.resolve())
        lot = CACHE / (c + ".lots")
        if not lot.exists():
            for d in roots:
                p = next(
                    (d / (c + ext) for ext in [".lots", ".jsonl"] if (d / (c + ext)).is_file()), None
                )
                if p:
                    lot.symlink_to(p.resolve())
                    break
        if not lot.exists():
            with lot.with_suffix(".partial").open("w") as f:
                for g, p in belt.batch.whole_lots(
                    belt.batch.scan.parcels.archive_polygons(path.read_bytes(), labels=True)
                ):
                    print(json.dumps([p, g.wkb_hex]), file=f)
            lot.with_suffix(".partial").replace(lot)
        report[c] = dict(url=url, sha256=h, bytes=path.stat().st_size, lots_sha256=sha(lot))
        print(c, flush=True)
    return report


def lot_stream(code):
    from itertools import islice

    with (CACHE / (code + ".lots")).open() as f:
        while True:
            lines = list(islice(f, 4096))
            if not lines:
                break
            labels, wkbs = zip(*(json.loads(line) for line in lines))
            yield labels, sh.from_wkb(wkbs)


def coverage(data, windows, moj):
    by_code = defaultdict(list)
    results = {}
    for s, w in zip(data["seeds"], windows):
        if w["first_stop"]:
            continue
        k = s["id"]
        results[k] = dict(
            lots=0, small=0, low_lots=[], missing=[c for c in s["towns"] if "error" in moj[c]]
        )
        for c in s["towns"]:
            if "error" not in moj[c]:
                by_code[c].append((k, window(s["point"]), sh.Point(w["low"])))
    for code, rows in by_code.items():
        tree = sh.STRtree([a[1] for a in rows])
        for labels, gs in lot_stream(code):
            ii, jj = tree.query(gs, predicate="intersects")
            if not len(ii):
                continue
            for i, j in zip(ii, jj):
                k, _, pt = rows[j]
                d = results[k]
                g = gs[i]
                m2 = transform(EQUAL, g).area
                d["lots"] += 1
                d["small"] += int(m2 < 1000)
                if g.covers(pt):
                    d["low_lots"].append(dict(code=code, **labels[i], area_m2=m2))
        print(code, sum(bool(r["low_lots"]) for r in results.values()), flush=True)
    return results


def low_towns(data, windows):
    out = defaultdict(dict)
    pts = [(s["id"], sh.Point(w["low"])) for s, w in zip(data["seeds"], windows) if not w["first_stop"]]
    for pref in PREFS + ["10"]:
        for gs, (names, codes) in vector(f"N03-20260101_{pref}_GML.zip", "", ["N03_004", "N03_007"]):
            tree = sh.STRtree(gs)
            for k, point in pts:
                for i in tree.query(point, predicate="covered_by"):
                    if codes[i] and codes[i].isdigit():
                        out[k][codes[i]] = names[i]
    return dict(out)


def districts_fetch(codes, moj):
    import snowrecon_honshu_mojgaps as gap

    gap.ROOT = CACHE
    gap.dirs = lambda code: (CACHE, CACHE)
    gap.P2 = CACHE
    pinned = read(gap.PINS)["sha256"]

    def prep(c):
        f = c + ".zip"
        if (OLD / "gaps" / f).is_file() and not (CACHE / f).exists():
            (CACHE / f).symlink_to(OLD / "gaps" / f)
        get(f, gap.ESTAT.format(c))
        if f in pinned and sha(CACHE / f) != pinned[f]:
            raise ValueError(f)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(prep, sorted(codes)))
    for c in sorted(codes):
        if "error" in moj[c]:
            continue
        idx = c + ".index"
        if (OLD / "gaps" / idx).is_file() and not (CACHE / idx).exists():
            (CACHE / idx).symlink_to(OLD / "gaps" / idx)
        gap.inventory(c)
        if idx in pinned and sha(CACHE / idx) != pinned[idx]:
            raise ValueError(idx)


def analyze_gaps(data, windows, moj, cov):
    import re
    import snowrecon_honshu_mojgaps as gap

    gap.ROOT = CACHE
    loc = low_towns(data, windows)
    result = {}
    for code in sorted({c for v in loc.values() for c in v}):
        regions = gap.districts(code)
        idx = read(CACHE / (code + ".index")) if "error" not in moj[code] else None
        strips = defaultdict(list)
        for w in windows:
            k = w["id"]
            if k not in cov or code not in loc[k]:
                continue
            pt = sh.Point(w["low"])
            names = sorted({n for n, g in regions if n and g.covers(pt)})
            hit = cov[k]["low_lots"]
            row = result[k] = dict(
                code=code,
                town=loc[k][code],
                districts=names,
                category=None,
                arbitrary=[],
                on_strip=False,
            )
            if hit:
                row["reason"] = (
                    "coverage_stop" if max(v["area_m2"] for v in hit) >= 1000 else "base_size"
                )
                continue
            if idx is None:
                row["reason"] = "archive_unavailable"
                continue

            def match(name):
                a = gap.norm(name)
                return bool(a) and any(
                    gap.norm(n) == a
                    or (name.startswith("大字") and n.startswith("大字") and gap.norm(n).startswith(a))
                    or gap.norm(n).startswith(a + "字")
                    or re.fullmatch(re.escape(a) + "[０-９一二三四五六七八九十]+丁目", gap.norm(n))
                    for n in names
                )

            row["reason"] = "no_low_lot"
            row["arbitrary"] = sorted(n for n in idx["arbitrary"] if match(n))
            row["public_district"] = any(match(n) for _, _, ns, _ in idx["public"] for n in ns)
            row["public_envelope"] = False
            for h, b, _, is_strip in idx["public"]:
                if sh.box(*b).covers(pt):
                    row["public_envelope"] = True
                    if is_strip:
                        strips[h].append((k, pt))
        if strips:
            with zipfile.ZipFile(CACHE / Path(moj[code]["url"]).name) as archive:
                for xml in belt.swarm.sheets(archive):
                    keys = strips.get(hashlib.sha256(xml).hexdigest())
                    if not keys:
                        continue
                    zone = int(re.search("<座標系>公共座標([0-9]+)系".encode(), xml)[1])
                    tr = belt.swarm.src.projection(zone)
                    for _, poly in gap.strip_polygons(xml):
                        for k, pt in keys:
                            if poly.covers(sh.Point(tr.transform(pt.x, pt.y, direction="INVERSE"))):
                                result[k]["on_strip"] = True
    for k, r in result.items():
        if r["reason"] == "no_low_lot":
            r["category"] = gap.classify(
                dict(near=cov[k].get("near")),
                r["on_strip"],
                r["arbitrary"],
                r["public_district"] or r["public_envelope"],
            )
    return result


def near_pixels(g, pt):
    # A strip can only be class a with an actual surveyed pixel in a numbered surface.
    import snowrecon_honshu_mojgaps as gap

    px, py = gap.pixel(pt.coords[0], 15)
    coords = np.arange(-16, 17)
    yy, xx = np.meshgrid(py + coords, px + coords)
    x, y = corridor.xy((xx.ravel() + 0.5) / 256, (yy.ravel() + 0.5) / 256)
    dist = gap.near_points(sh.points(x, y), pt.coords[0])
    ii = np.flatnonzero((dist <= 50) & sh.contains_xy(g, x, y))
    if not len(ii):
        return None
    vals = []
    for i in ii:
        col, row = int(xx.ravel()[i]), int(yy.ravel()[i])
        key = (15, col // 256, row // 256)
        if not (CACHE / corridor.tile_name(key)).exists():
            continue
        z = corridor.load_tile(key)[row % 256, col % 256]
        if np.isfinite(z):
            vals.append((float(z), float(dist[i]), [float(x[i]), float(y[i])]))
    return min(vals, default=None)


def low_details(data, windows, cov, diag):
    from snowrecon_honshu_mojgaps import classify
    from snowrecon_honshu_ledger import fingerprint
    from shapely.ops import polylabel

    corridor.DIR = CACHE
    existing = {r["key"] for r in read(inputs.HONSHU_LEDGER)["rows"]}
    bycode = defaultdict(list)
    for w in windows:
        if w["first_stop"]:
            continue
        k = w["id"]
        r = diag[k]
        if r["on_strip"] or cov[k]["low_lots"]:
            bycode[r["code"]].append((k, sh.Point(w["low"]), w["minimum_m"]))
    shapes = defaultdict(list)
    for code, items in bycode.items():
        for labels, gs in lot_stream(code):
            for k, p, z in items:
                for i in np.flatnonzero(sh.dwithin(gs, p, 0.001)):
                    g = gs[i]
                    if g.covers(p):
                        (lot,) = cov[k]["low_lots"]
                        assert all(lot[f] == labels[i][f] for f in ("所在", "地番"))
                        lot["fingerprint"] = fingerprint(code, [lot])
                        lot["existing"] = lot["fingerprint"] in existing
                        shapes[code[:2]].append((lot, g))
                    elif diag[k]["on_strip"]:
                        candidate = near_pixels(g, p)
                        if candidate is None:
                            continue
                        h, dist, pos = candidate
                        near = diag[k].get("near")
                        if not near or h - z < near["loss_m"]:
                            diag[k].update(
                                category=classify({"near": True}, True, None, None),
                                near=dict(new_low=pos, distance_m=dist, loss_m=h - z),
                            )
    for pref, items in shapes.items():
        for kind in ["08", "10"]:
            for gs, _ in vector(f"A13-15_{pref}_GML.zip", kind):
                tree = sh.STRtree(gs)
                for lot, g in items:
                    overlap = sh.make_valid(g).intersection(
                        sh.union_all(sh.make_valid(gs[tree.query(g)]))
                    )
                    crs = corridor.core.local_crs(g)
                    metric = corridor.core.to_metres(overlap, crs)
                    width = max(
                        (
                            polylabel(p, tolerance=0.01).distance(p.boundary) * 2
                            for p in sh.get_parts(metric)
                            if p.area > 0
                        ),
                        default=0.0,
                    )
                    lot.setdefault("a13", {})[kind] = dict(
                        area_m2=transform(EQUAL, overlap).area,
                        inscribed_diameter_m=width,
                        review=bool(not overlap.is_empty and width <= 5),
                    )


def low_snow(windows):
    climate.CACHE = CACHE
    cells = {climate.mesh_code(*w["low"][::-1]) for w in windows if "low" in w}
    for edition in ["G02-12", "G02-22"]:
        hashes = {n: sha(CACHE / f"{edition}_{n}-jgd_GML.zip") for n in {c[:4] for c in cells}}
        depths = climate.load_mesh(cells, hashes, source=edition)
        for w in windows:
            if "low" in w:
                mesh = climate.mesh_code(*w["low"][::-1])
                w["low_cell"] = mesh
                w.setdefault("low_cm", {})[edition] = depths.get(mesh)


def pin_inputs(moj):
    # The committed inventory includes empty GSI responses. A missing file is never a zero elevation.
    names = sorted(
        p.name for p in CACHE.iterdir() if p.suffix in {".png", ".zip", ".lots", ".index", ".pbf"}
    )
    known = read("scripts/snowrecon_honshu_mojgaps_sources.json")["sha256"].copy()
    for k, v in read("scripts/snowrecon_honshu_snowbelt_sources.json").items():
        known[k] = v["sha256"]
    known.update(read("scripts/snowrecon_honshu_corridors_b_sources.json")["lots"])
    for v in moj.values():
        if "sha256" in v:
            name = Path(v["url"]).name
            known[name] = v["sha256"]
            known[name[:5] + ".lots"] = v["lots_sha256"]
    pins = {}
    for n in names:
        h = belt.digest(CACHE / n)
        if n in known and h != known[n]:
            raise ValueError("changed input " + n)
        pins[n] = h
    return dict(
        openskimap=dict(url=order.URL, sha256=order.PIN),
        moj=moj,
        sha256=pins,
        gsi=corridor.lidar.dem.GSI,
        mlit=belt.MLIT,
        wikidata=read("scripts/snowrecon_story_sources.json")["sources"]["jp_wd"]["sha256"],
    )


def guard_cache(pins):
    if sha(order.CACHE) != order.PIN:
        raise ValueError("OpenSkiMap")
    from snowrecon_story_japan import digest
    if pins["wikidata"] != digest(read("scripts/snowrecon_story_japan.json")["wikidata"]["rows"]):
        raise ValueError("Wikidata")
    for n, h in pins["sha256"].items():
        if belt.digest(CACHE / n) != h:
            raise ValueError(n)


def gap_stop(covered, available):
    return available > 0 and (available - covered) * 10 > 7 * available


def replay(pins):
    guard_cache(pins)
    d = inventory()
    windows = screen(d, snow(d["seeds"]), forest(d["seeds"]))
    low_snow(windows)
    m = pins["moj"]
    assert set(m) == set(towns(d, windows))
    cov = coverage(d, windows, m)
    diag = analyze_gaps(d, windows, m, cov)
    low_details(d, windows, cov, diag)
    return d, windows, cov, diag


PACKET = OUT.with_name("snowrecon_honshu_closed_packet.csv")


def vertical_tier(
    relief, median, p25, *, base=True, low_on_base=True, other=True, snow=False, steep_warning=False
):
    # This test is deliberately stricter than the earlier ledger’s largest-deficit rule.
    margin = read(inputs.HONSHU_GATES)["discretion_margin_m"]
    if not base:
        return "fail", "forest"
    if not low_on_base:
        return "fail", "low_outside_base"
    if not other:
        return "fail", "other"
    misses = []
    for gate, v, limit in [("relief", relief, 150), ("return", median, 150), ("p25", p25, 140)]:
        if v is None or not np.isfinite(v):
            return "fail", gate
        if v < limit:
            misses.append((gate, limit - v))
    if len(misses) > 1 or any(v > margin for _, v in misses):
        return "fail", misses[0][0]
    if not snow:
        return "unverified", "snow"
    return ("discretion" if misses else "pass"), None


def base_clear(a13):
    return all(a13[k]["area_m2"] == 0 for k in ("08", "10"))


def report(data, windows, cov, diag):
    rows = []
    for s, w in zip(data["seeds"], windows):
        assert s["id"] == w["id"]
        if w["first_stop"]:
            continue
        k = s["id"]
        r = diag[k]
        cov[k]["missing"].sort()
        status = "status_exclusion" if k in ("HON-013", "HON-018") else r["reason"]
        rows.append(
            dict(
                origin="B71-closed",
                site=k,
                tier="gap_hold",
                first_stop=status,
                registry="hold",
                pref_forest="verify via registry",
                snow_status="unverified",
                low=w["low"],
                snow_g02_12_cm=w["low_cm"]["G02-12"],
                snow_g02_22_cm=w["low_cm"]["G02-22"],
                coverage=cov[k],
                diagnosis=r,
            )
        )
    return dict(**data, windows=windows, rows=rows, funnel=funnel(data["seeds"], windows, rows))


def funnel(seeds, windows, rows):
    reasons = Counter(r["diagnosis"]["reason"] for r in rows)
    supplied = len(rows) - reasons["archive_unavailable"]
    covered = sum(bool(r["coverage"]["low_lots"]) for r in rows)
    if not gap_stop(covered, supplied):
        raise ValueError("Gap backup no longer applies. Resume site growth before publication.")
    return dict(
        sources=dict(Counter(a["source"] for s in seeds for a in s["sources"])),
        seeds=len(seeds),
        windows=len(windows),
        screen=dict(Counter(w["first_stop"] or "parcel_check" for w in windows)),
        northern_snow_stops=sum(
            s["pref"] in PREFS[:4] and w["first_stop"] == "snow_window" for s, w in zip(seeds, windows)
        ),
        low_archive=supplied,
        numbered_low=covered,
        missing_low=supplied - covered,
        lot_window_hits=sum(r["coverage"]["lots"] for r in rows),
        below_1000m2=sum(r["coverage"]["small"] for r in rows),
        diagnosis=dict(reasons),
        categories=dict(Counter(r["diagnosis"]["category"] for r in rows if r["diagnosis"]["category"])),
        gap_hold=len(rows),
        growth_started=False,
        assemblies=0,
        passes=0,
        discretion=0,
    )


def packet(d):
    import csv

    f = io.StringIO()
    out = csv.writer(f, lineterminator="\n")
    out.writerow(
        "seed code municipality low_lon low_lat eStat_district 所在 地番 area_m2 reason gap_class request registry".split()
    )
    for r in d["rows"]:
        q = r["diagnosis"]
        for lot in r["coverage"]["low_lots"] or [{}]:
            out.writerow(
                [
                    r["site"],
                    q["code"],
                    q["town"],
                    *r["low"],
                    " / ".join(q["districts"]) or "unknown",
                    lot.get("所在", "unknown"),
                    lot.get("地番", "unknown"),
                    lot.get("area_m2", ""),
                    r["first_stop"],
                    q["category"] or "",
                    "地積測量図 / 公図" if not lot and r["first_stop"] != "status_exclusion" else "hold",
                    r["registry"],
                ]
            )
    return f.getvalue()


def exact(row, keys, optional=""):
    if not set(keys.split()) <= row.keys() <= set((keys + " " + optional).split()):
        raise ValueError("closed schema")


def check(d):
    from check_snowrecon_story import safe

    safe(d)
    exact(d, "seeds station outside windows rows funnel", "_inputs")
    seen = set()
    for s in d["seeds"]:
        exact(s, "id pref point towns sources operating morioka_m")
        if s["operating"]:
            exact(s["operating"], "contains name_en name_ja openskimap_id osm_id short_ja source status")
        if not all(c.isdigit() and len(c) == 5 for c in s["towns"]):
            raise ValueError("municipality")
        for a in s["sources"]:
            exact(a, "id source point pref", "name status end")
            if a["id"] in seen:
                raise ValueError("duplicate source")
            seen.add(a["id"])
    if len(seen) != 162 or len(d["outside"]) != 5:
        raise ValueError("source census changed")
    for w in d["windows"]:
        exact(
            w,
            "id a13_pct first_stop maximum_cm valid_pixels window_pixels",
            "low low_cell low_cm maximum_m minimum_m relief_m fall_line_low fall_line_span_m fall_line_cell fall_line_cm",
        )
        exact(w["a13_pct"], "08 10")
        if "low" in w:
            exact(w["low_cm"], "G02-12 G02-22")
    for r in d["rows"]:
        exact(
            r,
            "origin site tier first_stop registry pref_forest snow_status low snow_g02_12_cm snow_g02_22_cm coverage diagnosis",
        )
        if (r["origin"], r["tier"], r["registry"], r["pref_forest"], r["snow_status"]) != (
            "B71-closed",
            "gap_hold",
            "hold",
            "verify via registry",
            "unverified",
        ):
            raise ValueError("hold")
        q = r["diagnosis"]
        exact(
            q,
            "code town category districts arbitrary on_strip reason",
            "public_district public_envelope near",
        )
        if "near" in q:
            exact(q["near"], "new_low distance_m loss_m")
        exact(r["coverage"], "lots small low_lots missing")
        for lot in r["coverage"]["low_lots"]:
            exact(lot, "code 所在 地番 area_m2 fingerprint existing a13")
            exact(lot["a13"], "08 10")
            for info in lot["a13"].values():
                exact(info, "area_m2 inscribed_diameter_m review")
    assert [s["id"] for s in d["seeds"]] == [w["id"] for w in d["windows"]]
    assert [r["site"] for r in d["rows"]] == [w["id"] for w in d["windows"] if not w["first_stop"]]
    assert d["funnel"] == funnel(d["seeds"], d["windows"], d["rows"])


def check_public():
    d = read(OUT)
    check(d)
    assert PACKET.read_text() == packet(d)


def publish(d):
    check(d)
    PACKET.write_text(packet(d))
    write(OUT, inputs.stamped(inputs.HONSHU_CLOSED, d))
    print(d["funnel"])


def prepare(roots):
    """Hydrate the private cache. Recheck the archive service only on explicit fetch."""
    order.extract(order.CACHE, False)
    CACHE.mkdir(exist_ok=True, parents=True)
    get("tohoku.pbf", read("scripts/snowrecon_honshu_snowbelt_sources.json")["tohoku.pbf"]["url"])
    acquire([s["point"] for s in sources() if s["source"] != "Wikidata"])
    d = inventory()
    acquire([s["point"] for s in d["seeds"]])
    w = screen(d, snow(d["seeds"]), forest(d["seeds"]))
    for cell in {climate.mesh_code(*r["low"][::-1])[:4] for r in w if "low" in r}:
        name = f"G02-12_{cell}-jgd_GML.zip"
        get(name, belt.MLIT + "G02/G02-12/" + name)
    m = fetch_moj(towns(d, w), roots)
    districts_fetch({c for r in low_towns(d, w).values() for c in r}, m)
    write(CACHE / "proposed_sources.json", pin_inputs(m))


def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("seeds", "fetch", "scan", "publish", "check"))
    ap.add_argument("--root", action="append", type=Path, default=[])
    args = ap.parse_args()
    if args.action == "check":
        return check_public()
    if args.action == "fetch":
        return prepare(args.root)
    if args.action == "seeds":
        print(order.encode(inventory()))
        return
    pins = read(PINS)
    if args.action == "scan":
        d = report(*replay(pins))
        check(d)
        write(CACHE / "scan.json", {"pins": sha(PINS), "report": d})
    else:
        guard_cache(pins)
        scan = read(CACHE / "scan.json")
        if scan["pins"] != sha(PINS):
            raise ValueError("Re-run scan with the current pins")
        publish(scan["report"])


if __name__ == "__main__":
    main()
