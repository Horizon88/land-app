"""Read public disposal evidence and municipal land assets. No title searches."""

from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit
import csv
import hashlib
import io
import json
import os
import re
import time
import unicodedata
import zipfile
import shapely as sh
import snowrecon_honshu_ledger as ledger
import snowrecon_kokuyu2025 as national
import snowrecon_honshu_snowbelt as belt
from snowrecon_honshu_ledger import inputs, core, b, lidar, encode

D = Path(os.environ.get("DISPOSAL_CACHE", "/tmp/honshu-disposals"))
P = national.D / "p1"
SOURCES = Path("scripts/snowrecon_honshu_disposals_sources.json")


def read(p):
    return json.loads(Path(p).read_bytes())


def save(p, obj):
    Path(p).write_text(encode(obj) + "\n")


def norm(value):
    return re.sub("^大字", "", unicodedata.normalize("NFKC", value).strip()).replace("ヶ", "ケ")


def arbitrary(code):
    target = D / (code + ".arbitrary")
    name, pin = read(P / (code + ".src"))
    if (
        ledger.digest(P / name) != pin["sha256"]
        or read("scripts/snowrecon_honshu_snowbelt_sources.json")[name] != pin
    ):
        raise ValueError(code)
    if target.exists():
        return read(target)
    labels = set()
    with zipfile.ZipFile(P / name) as archive:
        for sheet in ledger.a.sheets(archive):
            if "<座標系>任意".encode() not in sheet:
                continue
            for part in sheet.decode("utf-8-sig").split("<筆 ")[1:]:
                fields = dict(
                    re.findall(r"<(所在|大字名|丁目名|小字名|予備名|地番)>([^<]+)", part.split("</筆>", 1)[0])
                )
                place = fields.get("所在") or "".join(
                    fields.get(k, "") for k in ("大字名", "丁目名", "小字名", "予備名")
                )
                if place and "地番" in fields:
                    labels.add((norm(place), fields["地番"]))
    save(target, sorted(labels))
    return read(target)


def asset_fields(c, r):
    # Only the indicated columns of the pinned editions are interpreted.
    if c == "20201" and str(r[5]).endswith("土地") and r[19] in ("行政財産", "普通財産"):
        if "スキー場" in str(r[15]):
            return "ski_site", r[16], r[25]
        if r[24] == "山林/山林/山林":
            return "forest", r[16], r[25]
    if c == "21203" and r[2] == "土地" and r[13] in ("行政財産", "普通財産"):
        if "スキー場跡地" in r[3]:
            kind = "former_ski"
        elif "山林" in r[3]:
            kind = "forest"
        else:
            return
        return kind, r[4].removeprefix("高山市"), r[11]
    if c == "21604" and r[14] == "土地" and r[25] in ("行政財産", "普通財産") and "スキー場" in r[2]:
        return "ski_lift", r[8].replace("/", ""), r[39]
    if c == "20206" and r[0].endswith("/土地") and r[2].startswith("山林") and r[15] == "0:自己資産":
        return "forest", r[3], r[8]
    if (
        c == "20214"
        and r[6].endswith("／土地")
        and r[19] == "山林"
        and r[21] in ("行政財産", "普通財産")
        and r[24] == "現存"
    ):
        address = re.search("（([^（）]+)）$", r[4])
        return "forest", address[1] if address else "", r[13]
    if c == "15461" and r[5] == "山林" and r[6] == "土地" and r[9] in ("行政財産", "普通財産"):
        return "forest", r[4].removeprefix("湯沢町"), r[14]


def extract(code, raw):
    if code == "21217":
        # Hida's PDF stores text out of reading order. Read the title and
        # location in the same column and require the land and area cells.
        import fitz

        with fitz.open(stream=raw, filetype="pdf") as pdf:
            for page in pdf:
                if "スキー場" not in page.get_text():
                    continue
                words = page.get_text("words")
                for x, y, _, _, title, *_ in words:
                    if not (130 < x < 136 and "スキー場" in title and "用地" in title):
                        continue

                    def field(left, right, dy):
                        return "".join(
                            s for a, b, _, _, s, *_ in words if left < a < right and abs(b - y - dy) < 2
                        )

                    if field(965, 990, 13) != "土地" or field(615, 640, 0) not in ("普通財産", "行政財産"):
                        continue
                    area = field(900, 965, 25).replace(",", "")
                    yield (page.number + 1) * 1000 + int(y), (
                        "ski_site",
                        field(130, 375, 25),
                        float(area) if area else None,
                    )
        return
    if code == "15210":
        import fitz

        with fitz.open(stream=raw, filetype="pdf") as pdf:
            lines = [x.strip() for p in pdf for x in p.get_text().splitlines()]
        for j, x in enumerate(lines):
            if "スキー場" in x and x.endswith("土地") and lines[j + 3] in ("行政財産", "普通財産"):
                area = re.fullmatch(r"([0-9.,]+) *平方メートル", lines[j + 5])
                yield j + 1, (
                    "former_ski" if x.startswith("旧") else "ski_site",
                    lines[j + 1].removeprefix("十日町市"),
                    float(area[1].replace(",", "")) if area else None,
                )
        return
    if code == "06201":
        import fitz

        with fitz.open(stream=raw, filetype="pdf") as pdf:
            lines = [x.strip() for p in pdf for x in p.get_text().splitlines()]
        for j, x in enumerate(lines):
            if x in ("山林", "山林（実測済）") and lines[j - 1] in ("行政財産", "普通財産"):
                yield j + 1, (
                    "forest",
                    lines[j - 2].removeprefix("山形市"),
                    float(lines[j + 1].split()[0].replace(",", "")),
                )
        return
    if code == "21203":
        import xlrd

        s = xlrd.open_workbook(file_contents=raw).sheet_by_index(0)
        rows = (s.row_values(i) for i in range(s.nrows))
    else:
        import openpyxl

        book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        rows = (book["事業用資産"] if code == "20201" else book.worksheets[0]).values
    for j, r in enumerate(rows, 1):
        if j < 3:
            continue
        if not any(isinstance(v, str) and ("山林" in v or "スキー場" in v) for v in r):
            continue
        if fields := asset_fields(code, r):
            yield j, fields


def parse(address):
    m = re.fullmatch(
        r"([一-龥々ヶケァ-ヶぁ-ん]+)([0-9]+(?:-[0-9]+)*)",
        unicodedata.normalize("NFKC", str(address or "")).strip(),
    )
    return (norm(m[1]), m[2]) if m else None


def match_code(code, records):
    missing = code in ("06201", "20201")
    index = defaultdict(list)
    wanted = Counter(parse(v[1]) for _, v in records)
    if not missing:
        with (P / (code + ".lots")).open() as src:
            for line in src:
                p, w = json.loads(line)
                key = norm(p["所在"]), p["地番"]
                if key in wanted:
                    index[key].append((p, w))
        local = {tuple(x) for x in arbitrary(code) if tuple(x) in wanted}
    result = []
    geoms = {}
    for j, (kind, addr, area) in records:
        key = parse(addr)
        r = dict(row=j, use=kind, area_m2=area, match="none")
        if not key:
            r["reason"] = "nonstandard_label"
        elif not area or area <= 0:
            r["reason"] = "no_positive_area"
        elif missing:
            r["reason"] = "archive_unavailable"
        elif wanted[key] > 1 or len(index[key]) > 1 or (index[key] and key in local):
            r["reason"] = "ambiguous"
        elif index[key]:
            p, w = index[key][0]
            r.update(p, match="public", key=ledger.fingerprint(code, [p]))
            geoms[r["key"]] = w
        elif key in local:
            r.update(所在=key[0], 地番=key[1], match="arbitrary", reason="local_coordinates")
        else:
            r["reason"] = "no_exact_label"
        result.append(r)
    return result, geoms


def overlays(pref):
    group = {}
    for s in assets():
        if s["code"].startswith(pref):
            group.update(read(D / (s["code"] + ".matched"))[1])
    if not group:
        return
    gs = {k: sh.from_wkb(v) for k, v in group.items()}
    box = sh.box(*sh.total_bounds(list(gs.values()))).buffer(0.001)
    trees = [national.forest(pref, x) for x in ("a13", "gis", "a45")]
    farm = sh.STRtree([g for g, _ in b.batch.permits.features(national.mlit(pref, "A12"), box)])
    hoan = sh.STRtree(b.load_kind(national.mlit(pref, "A13"), "hoan", box, simplify=False, windowed=True))
    zones = national.land(pref, box)
    data = {}
    for k, g in gs.items():
        ev = national.evidence(core.to_metres(g, national.crs(pref)), trees)
        data[k] = dict(
            national=national.lot_result(ev)["kokuyu2025"],
            a13=ev["a13_m2"] > 0,
            a45=ev["a45_m2"] > 0,
            farm=b.hits(g, farm),
            protection=b.hits(g, hoan),
            land=b.batch.status(g, zones),
        )
    save(D / (pref + ".overlay"), data)
    print(pref, len(gs), flush=True)


def abandoned_lines():
    import osmium

    lines = []
    reader = (
        osmium.FileProcessor(str(P / "chubu.pbf"))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("aerialway", "disused:aerialway", "abandoned:aerialway"))
    )
    for way in reader:
        if (
            way.tags.get("aerialway") in ("abandoned", "disused")
            or way.tags.get("disused") == "yes"
            or way.tags.get("abandoned") == "yes"
            or way.tags.get("disused:aerialway")
            or way.tags.get("abandoned:aerialway")
        ) and len(way.nodes) > 1:
            lines.append([(n.lon, n.lat) for n in way.nodes])
    save(D / "lifts", lines)


def first_land(flag):
    if flag["a13"] or not flag["national"]["clear10"] or flag["national"]["contract_code_10m"] or flag["a45"]:
        return "national"
    if flag["farm"]:
        return "farm"
    if flag["protection"]:
        return "protection"
    if flag["land"] not in ("none", "notice"):
        return "land"


def components(rows, geom):
    # A municipal inventory does not itself constitute a single marketed assembly.
    # Join only common edges within one use and one stop class. Never bridge a road gap.
    remaining = {r["key"]: r for r in rows if r["match"] == "public"}
    while remaining:
        seed = remaining.pop(min(remaining))
        group = [seed]
        for r in group:
            g = geom[r["key"]]
            for key, s in list(remaining.items()):
                if (r["use"], r["stop"]) != (s["use"], s["stop"]):
                    continue
                h = geom[key]
                if g.touches(h) and g.intersection(h).length > 0:
                    group.append(remaining.pop(key))
        yield group


def grid_measures(g, source, step):
    import numpy as np

    spans = []
    runs = []
    for res in ((3, 2, 4, 5) if step == 3 else (5,)):
        offsets = lidar.OFFSETS if step == 3 else [(x / 4, y / 4) for x in range(4) for y in range(4)]
        for off in offsets:
            grid, dst, inside = lidar.resample(g, *source[:2], res, off)
            _, span = lidar.diagnose(grid, inside, res)
            if span is None:
                if not spans:
                    return None
                return first, None
            slopes = np.hypot(*np.gradient(grid, res))
            run, _ = belt.terrain.steep_runs(grid, inside & (slopes > np.tan(np.radians(35))), res)
            if not spans:
                first = grid, dst, inside, span, float(run)
            spans.append(span)
            runs.append(run)
    return first, dict(
        median_m=float(np.median(spans)), p25_m=float(np.percentile(spans, 25)), max_steep_m=float(max(runs))
    )


def measure_geometry(code, g):
    import numpy as np
    import snowrecon_tbar as lift
    import snowrecon_routes as routes
    from scipy.ndimage import map_coordinates

    result = dict(
        dem=None,
        low=None,
        relief_m=None,
        return_m=None,
        robustness=None,
        road_m=None,
        steep_m=None,
        tbar_ok=None,
        cat_m=None,
    )
    for layer, step in [("dem1a_png", 3), ("dem5a_png", 5)]:
        source = lidar.surface(g, layer)
        if source[2] != 1:
            continue
        measured = grid_measures(g, source, step)
        if not measured:
            continue
        (grid, dst, inside, ret, steep), stats = measured
        low = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)
        top = np.unravel_index(np.where(inside, grid, -np.inf).argmax(), grid.shape)
        pt = sh.Point(dst * (low[1] + 0.5, low[0] + 0.5))
        crs = core.local_crs(g)
        base = core.from_metres(pt, crs)
        access = b.batch.access(base.coords[0], belt.road_index(code), details=True)
        route = routes.shortest_path(np.where(inside, grid, np.nan), low, top, step, 25)

        def height(xy):
            inv = ~dst
            return map_coordinates(
                grid, [xy[..., 1] * inv.e + inv.f - 0.5, xy[..., 0] * inv.a + inv.c - 0.5], order=1
            )

        tbar = lift.search(core.to_metres(g, crs), height, np.array(pt.coords[0]))
        result.update(
            dem="DEM1A" if step == 3 else "DEM5A",
            low=list(base.coords[0]),
            relief_m=float(np.ptp(grid[inside])),
            return_m=ret,
            steep_m=steep,
            robustness=stats,
            road_m=access and access["distance_m"],
            tbar_ok=tbar is not None,
            cat_m=(
                float(np.linalg.norm(np.diff(route, axis=0), axis=1).sum() * step)
                if route is not None
                else None
            ),
        )
        break
    return result


def measure_code(code):
    belt.CACHE = P
    rows, w = read(D / (code + ".matched"))
    if not w:
        return
    geom = {k: sh.from_wkb(v) for k, v in w.items()}
    flags = read(D / (code[:2] + ".overlay"))
    for row in rows:
        if row["match"] == "public":
            row["stop"] = first_land(flags[row["key"]])
    groups = []
    for group in components(rows, geom):
        g = sh.union_all([geom[r["key"]] for r in group])
        key = ledger.fingerprint(code, group)
        path = D / (key + ".raw")
        save(path, measure_geometry(code, g))
        groups.append(
            dict(
                code=code,
                key=key,
                origin="A-disposal",
                lane="strict",
                use=group[0]["use"],
                lot_keys=[r["key"] for r in group],
                land_stop=group[0]["stop"],
                **read(path),
            )
        )
    save(D / (code + ".groups"), groups)
    print(code, len(groups), Counter(r["dem"] for r in groups), flush=True)


def raw(source, online=False):
    url = source["url"]
    path = D / "pages" / hashlib.sha256(url.encode()).hexdigest()
    if not path.exists() and online:
        import requests
        from protego import Protego

        def fetch(target):
            time.sleep(1.1)
            return requests.get(
                target,
                timeout=40,
                allow_redirects=False,
                headers={"User-Agent": "SnowRecon/1.0 (public land notices)"},
            )

        robots = fetch("https://" + urlsplit(url).netloc + "/robots.txt")
        if robots.status_code not in (404, 410) and (
            robots.status_code != 200 or not Protego.parse(robots.text).can_fetch(url, "SnowRecon")
        ):
            raise ValueError("robots hold")
        response = fetch(url)
        if response.status_code != 200 or hashlib.sha256(response.content).hexdigest() != source["sha256"]:
            raise ValueError(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    if ledger.digest(path) != source["sha256"]:
        raise ValueError(url)
    return path.read_bytes()


def assets():
    return [x for x in read(SOURCES)["sources"] if x["review"] == "asset"]


def match():
    for source in assets():
        c = source["code"]
        rows, w = match_code(c, list(extract(c, raw(source))))
        if not rows:
            raise ValueError(c)
        save(D / (c + ".matched"), [rows, w])
        area_review(c)


def area_review(c):
    rows, w = read(D / (c + ".matched"))
    for r in rows:
        if r["match"] != "public":
            continue
        g = sh.from_wkb(w[r["key"]])
        mapped = core.to_metres(g, national.crs(c[:2])).area
        r["mapped_m2"] = mapped
        # Screening tolerance only. Avoid treating partial asset entries as whole parcels.
        if abs(mapped - r["area_m2"]) > max(1, 0.05 * r["area_m2"]):
            w.pop(r.pop("key"))
            r.update(match="none", reason="area_conflict")
    save(D / (c + ".matched"), [rows, w])
    print(c, len(w), flush=True)
    return bool(w)


def snow(groups):
    cells = {ledger.climate.mesh_code(*r["low"][::-1]) for r in groups if r["low"]}
    depths = []
    ledger.climate.CACHE = P
    for edition in ("G02-12", "G02-22"):
        pins = {}
        for tile in {c[:4] for c in cells}:
            name = f"{edition}_{tile}-jgd_GML.zip"
            if not (P / name).is_file():
                raise ValueError(name)
            pins[tile] = read(belt.SOURCES)[name]["sha256"]
        depths.append(ledger.climate.load_mesh(cells, pins, source=edition))
    fit = read(belt.OUT)["calibration"]["fit"]
    for r in groups:
        cell = ledger.climate.mesh_code(*r["low"][::-1]) if r["low"] else None
        cm = depths[0].get(cell)
        v1, v2 = ledger.thresholds(cm)
        r.update(snow_cm=cm, snow_v1=v1, snow_v2=v2, gates={}, first_stop="diagnostic")
        ledger.climate_record(r, depths[1].get(cell))
        r["snow_regional_g02_22"] = ledger.climate.verdict(r["snow_g02_22_cm"], fit["threshold"], fit["se"])
        adjudicate(r)


def adjudicate(r):
    stats = r["robustness"] or {}
    median, p25 = stats.get("median_m"), stats.get("p25_m")
    relief = r["relief_m"]
    verdicts = [r[k] for k in ("snow_v2", "snow_g02_22_v2", "snow_regional_g02_22")]
    status = "fail" if "fail" in verdicts else "pass" if all(x == "pass" for x in verdicts) else "unverified"
    gates = dict(
        G0=r["land_stop"] not in ("national", "protection"),
        G1=r["land_stop"] not in ("farm", "land"),
        G2=r["low"] is not None,
        G3=r["dem"] == "DEM1A",
        G4=relief is not None and relief >= ledger.RETURN_MIN,
        G5=stats.get("max_steep_m") is not None and stats["max_steep_m"] < 100,
        G6=r["return_m"] is not None and r["return_m"] >= ledger.RETURN_MIN,
        G7={"fail": False, "pass": True}.get(status),
        G8=r["road_m"] is not None and r["road_m"] <= 1000,
    )
    vertical = ledger.vertical_tier(
        relief,
        median,
        p25,
        connected=r["return_m"],
        snow=status,
        other=r["land_stop"] is None and all(gates[k] is True for k in ("G0", "G1", "G2", "G3", "G5", "G8")),
    )
    stop = r["land_stop"] or next(
        (
            s
            for k, s in [
                ("G2", "no_dem"),
                ("G3", "provisional_dem"),
                ("G4", "relief"),
                ("G5", "steep_or_incomplete"),
                ("G6", "connected_return"),
                ("G8", "road"),
                ("G7", "snow"),
            ]
            if not gates[k]
        ),
        "return_grids",
    )
    if vertical["tier"] in ("pass", "discretion"):
        stop = "availability"
    r.update(
        gates=gates,
        terrain=vertical,
        first_stop=stop,
        tier="municipal_asset_hold",
        registry={"status": "hold"},
        match="public",
        seller_class="municipality",
    )


def measure():
    if ledger.digest(P / "chubu.pbf") != read(belt.SOURCES)["chubu.pbf"]["sha256"]:
        raise ValueError("OSM source changed")
    abandoned_lines()
    for pref in sorted({x["code"][:2] for x in assets()}):
        overlays(pref)
        for x in assets():
            if x["code"].startswith(pref):
                measure_code(x["code"])
    groups = [
        g
        for s in assets()
        if read(D / (s["code"] + ".matched"))[1]
        for g in read(D / (s["code"] + ".groups"))
    ]
    snow(groups)
    save(D / "measured", groups)


PACKET = Path("docs/snowrecon_honshu_disposals_packet.csv")
LIFTS = Path("scripts/snowrecon_honshu_swarm_a_lifts.json")


def publish():
    for s in read(SOURCES)["sources"]:
        raw(s)
    groups = read(D / "measured")
    # Re-evaluate cached measurements under the current rule before publication.
    for group in groups:
        adjudicate(group)
    by_key = {k: r for r in groups for k in r["lot_keys"]}
    trees = [
        sh.STRtree([sh.LineString(x) for x in lines]) for lines in (read(D / "lifts"), read(LIFTS).values())
    ]
    registers = []
    counts = Counter()
    matches = Counter()
    tiles = set()
    fingerprints = {}
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["所在", "地番", "code", "lane", "area", "seller_class", "checks"])
    for s in assets():
        c = s["code"]
        rows, w = read(D / (c + ".matched"))
        if c not in ("20201", "06201"):
            for suffix in (".lots", ".arbitrary"):
                fingerprints[c + suffix] = ledger.digest(
                    D / (c + suffix) if suffix == ".arbitrary" else P / (c + suffix)
                )
        if w:
            flags = read(D / (c[:2] + ".overlay"))
            fingerprints[c + ".road"] = ledger.digest(P / (c + ".road"))
        for lot in rows:
            matches[lot["match"]] += 1
            if lot["match"] != "public":
                lot["tier"] = "notice_hold"
                continue
            k = lot["key"]
            g = sh.from_wkb(w[k])
            group = by_key.pop(k)
            lot.update(flags=flags[k], assembly=group["key"], tier="municipal_asset_hold")
            for key, tree in zip(("osm_disused", "swarm_a_lifts"), trees):
                lot[key] = len(tree.query(g, predicate="intersects"))
                counts[key] += lot[key]
            if lot["use"] == "former_ski":
                writer.writerow(
                    [
                        lot["所在"],
                        lot["地番"],
                        c,
                        group["lane"],
                        lot["area_m2"],
                        "municipality",
                        "inventory only / " + group["first_stop"] + " / no lookup",
                    ]
                )
        for group in groups:
            if group["code"] != c:
                continue
            g = sh.union_all([sh.from_wkb(w[k]) for k in group["lot_keys"]])
            for layer, z in [("dem1a_png", 17), ("dem5a_png", 15)]:
                for x, y in belt.tiles(g, z):
                    tiles.add(f"{layer}-{z}-{x}-{y}.png")
                if group["dem"] == "DEM1A":
                    break
            group["gates"]["G2"] = g.covers(sh.Point(group["low"])) if group["low"] else False
            if group["low"] and not group["gates"]["G2"]:
                raise ValueError("low outside parcel")
            group["area_m2"] = sum(r["area_m2"] for r in rows if r.get("assembly") == group["key"])
            group["lots"] = [
                {k: r[k] for k in ("所在", "地番", "area_m2")}
                for r in rows
                if r.get("assembly") == group["key"]
            ]
            group["gates"]["G1"] = all(
                not flags[k]["farm"] and flags[k]["land"] in ("none", "notice") for k in group["lot_keys"]
            )
        registers.append(
            dict(
                code=c,
                source_sha256=s["sha256"],
                seller_class="municipality",
                lots=len(rows),
                area_m2=sum(r["area_m2"] or 0 for r in rows),
                match=Counter(r["match"] for r in rows),
                public_match_rate=len(w) / len(rows),
                entries=rows,
            )
        )
    if by_key:
        raise ValueError("stale groups")
    fingerprints["dem"] = hashlib.sha256(
        encode(
            {n: ledger.digest(Path(os.environ["SNOWRECON_DEM_CACHE"]) / n) for n in sorted(tiles)}
        ).encode()
    ).hexdigest()
    tiers = Counter(r["terrain"]["tier"] for r in groups)
    funnel = dict(
        notices=0,
        registers=len(registers),
        lots=sum(matches.values()),
        match=matches,
        assemblies=len(groups),
        measured=sum(r["dem"] is not None for r in groups),
        first_stop=Counter(r["first_stop"] for r in groups),
        terrain={k: tiers[k] for k in ("pass", "discretion", "fail", "unverified")},
        lift_intersections=counts,
    )
    data = dict(
        funnel=funnel,
        scope="Partial 2015–2026 public notice search. Municipal inventory only. Availability unknown. No registry requests.",
        registers=registers,
        rows=groups,
        registry="hold",
        national_credit=national.CREDIT,
        cache_sha256=fingerprints,
    )
    PACKET.write_text(buf.getvalue())
    save(inputs.HONSHU_DISPOSALS, inputs.stamped(inputs.HONSHU_DISPOSALS, data))
    print(funnel)


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["harvest", "match", "measure", "publish"])
    parser.add_argument(
        "--online", action="store_true", help="Fetch missing pinned public documents during harvest"
    )
    args = parser.parse_args()
    if args.stage == "harvest":
        for s in read(SOURCES)["sources"]:
            raw(s, args.online)
    elif args.stage == "match":
        match()
    elif args.stage == "measure":
        measure()
    else:
        publish()


if __name__ == "__main__":
    main()
