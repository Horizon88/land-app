"""Offline parcel evidence for Honshu inventory outlines. No ownership inference."""

from pathlib import Path
import json, os
import shapely as sh
import snowrecon_honshu_swarm_a as swarm
import snowrecon_honshu_sweep as sweep
import snowrecon_inputs as inputs

from collections import defaultdict, Counter
from functools import lru_cache
import numpy as np
from snowrecon_honshu_rules import metres, pinned
from snowrecon_honshu_closed import write
import snowrecon_honshu_mojgaps as gap

ROOT = inputs.ROOT
CACHE = Path(os.getenv("HONSHU_CARD_CACHE", Path.home() / ".cache/snowrecon/preserved-pr197-scan"))
FIXTURE = "tests/fixtures/honshu_card_lots.json"
OUT = "docs/snowrecon_honshu_cardlots.json"
OVERLAY = ROOT / OUT[:-5]
read = swarm.read

WORK = CACHE.parent / "honshu-cardlots"
# Unavailable in this offline snapshot. Leave these cards explicitly historical.
HISTORICAL_ONLY = {"04324", "07210"}


@lru_cache(None)
def archive(code):
    manifest = read("scripts/snowrecon_moj2026.json") + read(
        "scripts/snowrecon_honshu_swarm_a_sources.json"
    )
    (pin,) = [r for r in manifest if Path(r["url"]).name.startswith(code + "-")]
    name = Path(pin["url"]).name
    path = next(
        p / name
        for p in [CACHE / "gassan/inputs", CACHE / "p1", sweep.ROOT, CACHE.parent / "closed"]
        if (p / name).exists()
    )
    if sweep.sha(path) != pin["sha256"]:
        raise ValueError(name)
    return path


def derive():
    from concurrent.futures import ThreadPoolExecutor

    WORK.mkdir(exist_ok=True)
    groups = defaultdict(list)
    for r in read(swarm.OUT)["sites"]:
        if r["id"] in swarm.CODES:
            groups[r["code"]].append(r)

    def replay(item):
        code, rows = item
        if code in HISTORICAL_ONLY:
            return
        path = archive(code)
        mask = sh.union_all(
            [shape(p).envelope for r in rows for p in [r] + [x for x in r["lots"] if x["direct"]]]
        )
        sh.prepare(mask)
        parsed = [(g.wkb_hex, p) for g, p in swarm.nearby(path.read_bytes(), mask)]
        for r in rows:
            pid = r["id"]
            lots = swarm.select(shape(r), parsed)
            records = [
                dict(所在=p["所在"], 地番=p["地番"], direct=p["direct"], geometry=sh.geometry.mapping(g))
                for g, p in lots
            ]
            write(WORK / (pid + ".json"), dict(sha256=sweep.sha(path), lots=records))
            print(pid, len(r["lots"]), len(lots), flush=True)

    with ThreadPoolExecutor(2) as pool:
        list(
            pool.map(
                replay,
                sorted(groups.items(), key=lambda i: not any(r["id"] in read(FIXTURE) for r in i[1])),
            )
        )


def shape(p):
    return sh.geometry.shape(p["geometry"])


def osm(names=("tohoku.pbf", "chubu.pbf")):
    """Extract geometry only. Count buildings, never contact tags."""
    import osmium

    WORK.mkdir(exist_ok=True)
    src = [r for r in read(swarm.OUT)["sites"] if r["id"].startswith("HON-")]
    tree = sh.STRtree(
        [shape(r).envelope for r in src]
        + [shape(p).envelope.buffer(0.01) for r in src for p in r["lots"]]
    )
    factory = osmium.geom.WKBFactory()
    for name in names:
        result = defaultdict(list)
        stream = (
            osmium.FileProcessor(pinned(name))
            .with_locations()
            .with_areas()
            .with_filter(
                osmium.filter.KeyFilter("building", "natural", "waterway", "landuse", "area:highway")
            )
        )
        for f in stream:
            t = f.tags
            if t.get("building") not in (None, "no"):
                kind = "building"
            elif (
                t.get("natural") == "water" or t.get("waterway") == "riverbank" or t.get("area:highway")
            ):
                kind = "strip"
            elif t.get("landuse") == "residential":
                kind = "residential"
            else:
                continue
            if f.is_area():
                outer = next(iter(f.outer_rings()), None)
                if outer is None:
                    continue
                first = outer[0].location
                if not len(
                    tree.query(sh.Point(first.lon, first.lat), predicate="dwithin", distance=0.05)
                ):
                    continue
                geom = sh.make_valid(sh.from_wkb(factory.create_multipolygon(f)))
            elif f.is_node() and kind == "building":
                geom = sh.Point(f.location.lon, f.location.lat)
            else:
                continue
            if len(tree.query(geom, predicate="intersects")):
                result[kind].append(geom.wkb_hex)
        write(WORK / name, result)
        print(name, {k: len(v) for k, v in result.items()}, flush=True)


def deferred():
    import snowrecon_honshu_resume as resume

    sweep.configure()
    t, groups = resume.town("03366")
    geom = lru_cache(None)(t.usable)
    union = set()
    counts = []
    pins = set(read(sweep.SOURCES)["sha256"]) | set(read(resume.SOURCES)["sha256"])
    for i in range(11732, len(groups)):
        poly = sh.union_all([geom(j) for j in groups[i]])
        keys = {sweep.g.c.tile_name(k) for k in sweep.keys(poly, 17)}
        counts.append([i, len(keys), len(keys - pins)])
        union.update(keys)
    if len(counts) != 788:
        raise ValueError("deferred")
    return dict(total=len(union), additional=len(union - pins), rows=counts, stop="deferred_budget")


def completed(evidence):
    log = read("scripts/snowrecon_honshu_nishiwaga_tiles.json")
    return dict(evidence, stop="screened", remaining=log["remaining"], stops=log["stops"])


def terrain(row):
    from snowrecon_honshu_resume import exposure
    from snowrecon_terrain import elevation_grid, diagnose
    from snowrecon_lidar import surface, resample, dem

    def offline(url):
        name = "-".join(url.split("/")[-4:])
        path = next(
            (
                d / name
                for d in [
                    CACHE,
                    CACHE / "p1",
                    sweep.ROOT,
                    CACHE / "gassan/inputs",
                    CACHE.parent / "closed",
                    CACHE / "gaps",
                    CACHE / "corr",
                ]
                if (d / name).exists()
            ),
            None,
        )
        if not path:
            return None
        return path.read_bytes() or None

    candidates = []
    for g in row["groups"]:
        for lane in ("base", "combined"):
            stats = g.get(lane + "_metrics")
            if stats:
                ids = g["base"] + (g["through"] if lane == "combined" else [])
                candidates.append((stats["return_15_25_m"], ids, stats))
    _, ids, m = max(candidates, key=lambda item: item[0])
    poly = sh.union_all([shape(row["lots"][i]) for i in ids])
    from unittest.mock import patch

    with patch.object(dem, "raw_tile", offline):
        if m["dem"] == "DEM1A":
            raw, src, ratio, _, digest = surface(poly)
            if digest != m["dem_digest"]:
                raise ValueError("DEM digest")
            step = 5
            z, _, mask = resample(poly, raw, src, step)
        else:
            z, mask, step, *_ = elevation_grid(poly)
    check, masks = diagnose(z, mask, step, m["dem"])
    if any(check[k] != m[k] for k in ("pct_35p", "steep_max_run_m", "return_15_25_m")):
        raise ValueError("terrain changed")
    angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
    # Same D8 path as the 3 m screen. Convert its cell counts and run to this grid.
    area, run = exposure(z, mask, masks["return"], angle)
    return dict(
        indices=ids,
        above30_m2=area / 9 * step**2,
        above30_run_m=run / 3 * step,
        **{k: m[k] for k in ("pct_35p", "steep_max_run_m", "dem", "return_15_25_m", "relief_m")},
    )


def ski():
    areas = list(sweep.rules.ski_index().geometries)
    mask = sh.union_all(
        [shape(r).envelope.buffer(0.05) for r in read(swarm.OUT)["sites"] if r["id"].startswith("HON-")]
    )
    sh.prepare(mask)
    for name, h in sweep.SKI.items():
        path = CACHE.parent / "honshu-retry" / name
        if sweep.sha(path) != h:
            raise ValueError(name)
        with path.open("rb") as f:
            next(f)
            for line in f:
                if line.strip() == b",":
                    continue
                if line.strip() == b"]}":
                    break
                feat = json.loads(line.rstrip(b",\r\n"))
                if not feat["geometry"]:
                    continue
                g = sh.force_2d(shape(feat))
                if mask.intersects(g):
                    m = metres(sh.make_valid(g))
                    areas.append(m.buffer(30) if sh.get_dimensions(m) < 2 else m)
            else:
                raise ValueError(name)
    bounds = metres(mask).envelope
    write(WORK / "ski.json", [g.wkb_hex for g in areas if bounds.intersects(g)])


def sheet_counts():
    """Count matching unplaced sheets but never turn their existence into mapped acreage."""
    import re

    gap.ROOT = CACHE / "gaps"
    result = {}
    for code in sorted(set(swarm.CODES.values())):
        rows = [r for r in read(swarm.OUT)["sites"] if r["id"].startswith("HON-") and r["code"] == code]
        names = {r["id"]: {gap.norm(p["所在"]) for p in r["lots"] if p["direct"]} for r in rows}
        if (gap.ROOT / (code + ".zip")).exists():
            for district, g in gap.districts(code):
                for row in rows:
                    if g.intersects(shape(row)):
                        names[row["id"]].add(gap.norm(district))
        try:
            path = archive(code)
        except StopIteration:
            continue
        counts = Counter()
        numbers = defaultdict(set)
        with swarm.zipfile.ZipFile(path) as z:
            for xml in swarm.sheets(z):
                if "<座標系>任意".encode() not in xml:
                    continue
                byplace = defaultdict(set)
                for part in xml.split("<筆 ".encode())[1:]:
                    match = re.search("<大字名>([^<]+)".encode(), part)
                    n = re.search("<地番>([^<]+)".encode(), part)
                    if match and n:
                        byplace[gap.norm(match[1].decode())].add(n[1])
                for pid, places in names.items():
                    hits = [
                        place
                        for place in byplace
                        if place and any(x.startswith(place) or place.startswith(x) for x in places if x)
                    ]
                    if hits:
                        counts[pid] += 1
                        numbers[pid].update((k, n) for k in hits for n in byplace[k])
        for pid, places in names.items():
            if any(places):
                result[pid] = [counts[pid], len(numbers[pid])]
    write(WORK / "sheets.json", result)


def hits(g, tree):
    return [
        x
        for x in tree.geometries[tree.query(g, predicate="intersects")]
        if (g.contains(x) if x.geom_type == "Point" else x.intersection(g).area > 0)
    ]


def replay_row(row):
    # Preserve indices for the historical terrain groups. Never transfer flags
    # between lots or accept a silent change to the evaluated footprint.
    pid = row["id"]
    historical = row["lots"]
    row["previous"] = len(historical)
    row["xml"] = None
    if row["code"] in HISTORICAL_ONLY:
        return
    replay = read(WORK / (pid + ".json"))
    if replay["sha256"] != sweep.sha(archive(row["code"])):
        raise ValueError(pid)
    row["xml"] = replay["sha256"]

    def key(p):
        return p["所在"], p["地番"], p["direct"]

    fresh = {key(p): p for p in replay["lots"]}
    if len(fresh) != len(replay["lots"]):
        raise ValueError((pid, "duplicate"))
    for old in historical:
        current = fresh.pop(key(old))
        if not shape(old).equals(shape(current)):
            raise ValueError((pid, key(old)))
    historical.extend(fresh[k] for k in sorted(fresh))


@lru_cache(None)
def old_window(code):
    # Reconstruct the original municipality filter from swarm.extract, only for explaining differences.
    return sh.union_all([g.envelope.buffer(0.003) for _, k, g, _ in swarm.sites() if k == code])


def classify(row, layers, osm_index, ski_index, sheets):
    pid = row["id"]
    outline = shape(row)
    lots = row["lots"]
    direct = sh.union_all([shape(p) for p in lots if p["direct"]])
    uncovered = outline.difference(direct)
    a13 = sweep.overlap(uncovered, layers["kokuyu"])
    pref = row["code"][:2]
    if (sweep.ROOT / (pref + ".gis")).exists():
        tree, _ = sweep.g.forest(pref)
        forest = sweep.core.from_metres(
            sweep.overlap(sweep.core.to_metres(uncovered, 6678), tree), 6678
        ).intersection(uncovered)
        basis = "国有林GIS 2025"
    else:
        forest = a13
        basis = "A13 2015"
    strip = sweep.overlap(uncovered.difference(forest), osm_index["strip"])
    shares = dict(
        numbered=row["coverage"],
        national=forest.area / outline.area,
        arbitrary=0,
        strip=strip.area / outline.area,
    )
    shares["unexplained"] = max(0, 1 - sum(shares.values()))
    assembly = pid in read(FIXTURE)
    label = (
        "MOJ lot outline"
        if assembly and shares["numbered"] >= 0.99
        else ("Search area · not a plot" if assembly else "Search area (OSM ski footprint) · not a plot")
    )
    if assembly and shares["numbered"] < 0.99:
        label += f" · Partial MOJ assembly · {shares['numbered']:.2%} of outline in numbered lots"
    card = dict(
        previous=row["previous"],
        xml=row["xml"],
        label=label,
        shares=shares,
        basis=basis,
        a13_08_uncovered=a13.area / outline.area,
        arbitrary_counts=sheets.get(pid),
        amx=False,
        lots=[],
        terrain=terrain(row) if assembly else None,
    )
    features = []
    for i, p in enumerate(lots):
        geom = shape(p)
        m = metres(geom)
        flags = {}
        for k, name in [("kokuyu", "08"), ("hoan", "10"), ("farm", "06"), ("private_plan", "09")]:
            hit = sweep.overlap(geom, layers[k])
            local = metres(hit)
            flags[name] = [local.area, sweep.penetration(m, local) if name in ("08", "10") else None]
        resort = sweep.overlap(m, ski_index).area
        buildings = len(hits(geom, osm_index["building"]))
        residential = metres(sweep.overlap(geom, osm_index["residential"])).area
        edge = None
        if i >= row["previous"]:
            if p["direct"] or old_window(row["code"]).intersects(geom):
                raise ValueError((pid, i, "review difference"))
            edge = sum(
                metres(geom.boundary.intersection(shape(x).boundary)).length for x in lots if x["direct"]
            )
            if not edge > 0:
                raise ValueError((pid, i, "missing edge"))
        lot = dict(
            shared_edge_m=edge,
            所在=p["所在"],
            地番=p["地番"],
            outline=p["direct"],
            area_m2=m.area,
            flags=flags,
            resort_m2=resort,
            buildings=buildings,
            residential_m2=residential,
            subdivision="mapped residential with buildings" if buildings and residential else "unknown",
            assessed_value="unknown",
        )
        card["lots"].append(lot)
        features.append(dict(type="Feature", properties=dict(index=i), geometry=p["geometry"]))
    write(OVERLAY / (pid + ".geojson"), dict(type="FeatureCollection", features=features))
    return card


def publish():
    swarm.CACHE = CACHE
    sweep.configure()
    OVERLAY.mkdir(exist_ok=True)
    sheets = read(WORK / "sheets.json")
    ski_index = sh.STRtree(sh.from_wkb(read(WORK / "ski.json")))

    def index(k):
        return sh.STRtree(
            sh.from_wkb(
                [w for name in ("chubu.pbf", "tohoku.pbf") for w in read(WORK / name).get(k, [])]
            )
        )

    osm_index = {k: index(k) for k in ["building", "strip", "residential"]}
    cards = {}
    bypref = defaultdict(list)
    for row in read(swarm.OUT)["sites"]:
        if row["id"] in swarm.CODES:
            replay_row(row)
            bypref[row["code"][:2]].append(row)
    for pref, rows in sorted(bypref.items()):
        for kind in ("A13", "A12"):
            if not (CACHE / f"{kind}-15_{pref}_GML.zip").exists():
                raise FileNotFoundError(pref)
        mask = sh.union_all([shape(p).envelope.buffer(0.001) for r in rows for p in [r, *r["lots"]]])
        layers = swarm.layers(pref, mask)
        for row in rows:
            cards[row["id"]] = classify(row, layers, osm_index, ski_index, sheets)
            print(row["id"], len(row["lots"]), flush=True)
    evidence = deferred()
    # df -k at the original budget decision. Do not rewrite history on rebuild.
    evidence["df_available_kib"] = 8317676
    sources = {
        p.name: sweep.sha(p)
        for p in [WORK / name for name in ("chubu.pbf", "tohoku.pbf", "ski.json", "sheets.json")]
        + [CACHE / f"{kind}-15_{pref}_GML.zip" for pref in bypref for kind in ("A13", "A12")]
        + [sweep.ROOT / (pref + ".gis") for pref in bypref if (sweep.ROOT / (pref + ".gis")).exists()]
    }
    data = dict(cards=cards, nishiwaga=completed(evidence), cache_sha256=sources)
    check(data)
    write(ROOT / OUT, inputs.stamped(OUT, data))


def check(data):
    def require(ok):
        if not ok:
            raise ValueError("Honshu card evidence changed")

    require(
        set(data) == {"cards", "nishiwaga", "cache_sha256"} and set(data["cards"]) == set(swarm.CODES)
    )
    import re

    require(
        all(
            re.fullmatch(
                r"(?:chubu|tohoku)\.pbf|(?:ski|sheets)\.json|A1[23]-15_\d\d_GML.zip|\d\d\.gis", k
            )
            and re.fullmatch("[a-f0-9]{64}", v)
            for k, v in data["cache_sha256"].items()
        )
    )
    require({p.name for p in OVERLAY.iterdir()} == {pid + ".geojson" for pid in swarm.CODES})
    pins = {
        Path(p["url"]).name[:5]: p["sha256"]
        for p in read("scripts/snowrecon_moj2026.json")
        + read("scripts/snowrecon_honshu_swarm_a_sources.json")
    }
    fixtures = read(FIXTURE)
    original = {r["id"]: r for r in read(swarm.OUT)["sites"]}
    for pid, c in data["cards"].items():
        require(
            set(c)
            == {
                "previous",
                "xml",
                "label",
                "shares",
                "basis",
                "a13_08_uncovered",
                "arbitrary_counts",
                "amx",
                "lots",
                "terrain",
            }
            and c["amx"] is False
        )
        require(c["basis"] in ("国有林GIS 2025", "A13 2015"))
        require((c["terrain"] is not None) == (pid in fixtures))
        if c["terrain"] is not None:
            require(
                set(c["terrain"])
                == {
                    "indices",
                    "above30_m2",
                    "above30_run_m",
                    "pct_35p",
                    "steep_max_run_m",
                    "dem",
                    "return_15_25_m",
                    "relief_m",
                }
            )
        shares = c["shares"]
        require(
            set(shares) == {"numbered", "national", "arbitrary", "strip", "unexplained"}
            and abs(sum(shares.values()) - 1) < 1e-7
            and min(shares.values()) >= 0
        )
        require(shares["numbered"] == original[pid]["coverage"])
        require(("Search area" in c["label"]) == (pid not in fixtures or shares["numbered"] < 0.99))
        overlay = read(OVERLAY / (pid + ".geojson"))
        require(
            c["previous"] == len(original[pid]["lots"]) <= len(c["lots"]) == len(overlay["features"])
        )
        require(set(overlay) == {"type", "features"} and overlay["type"] == "FeatureCollection")
        require(
            c["xml"] == pins[original[pid]["code"]]
            if original[pid]["code"] not in HISTORICAL_ONLY
            else c["xml"] is None
        )
        require(len({(p["所在"], p["地番"]) for p in c["lots"]}) == len(c["lots"]))
        for i, lot in enumerate(c["lots"]):
            require(
                set(lot)
                == {
                    "shared_edge_m",
                    "所在",
                    "地番",
                    "outline",
                    "area_m2",
                    "flags",
                    "resort_m2",
                    "buildings",
                    "residential_m2",
                    "subdivision",
                    "assessed_value",
                }
            )
            f = overlay["features"][i]
            require(
                f == dict(type="Feature", geometry=f["geometry"], properties={"index": i})
                and set(f["geometry"]) == {"coordinates", "type"}
            )
            require(set(lot["flags"]) == {"08", "10", "06", "09"})
            if i < c["previous"]:
                orig = original[pid]["lots"][i]
                require(
                    lot["outline"] == orig["direct"] and all(lot[k] == orig[k] for k in ("所在", "地番"))
                )
                require(f["geometry"] == orig["geometry"] and lot["shared_edge_m"] is None)
            else:
                require(not lot["outline"] and lot["shared_edge_m"] > 0 and c["xml"])
                require(
                    any(swarm.edges(shape(f), shape(x)) for x in original[pid]["lots"] if x["direct"])
                )
            require(lot["area_m2"] > 0 and lot["assessed_value"] == "unknown")
        if pid in fixtures:
            for role, pairs in fixtures[pid].items():
                require(
                    sorted(
                        [p["所在"], p["地番"]]
                        for p in c["lots"][: c["previous"]]
                        if p["outline"] == (role == "outline")
                    )
                    == pairs
                )
    deferred = data["nishiwaga"]
    require(set(deferred) == {"rows", "total", "additional", "stop", "df_available_kib", "remaining", "stops"})
    require(
        [x[0] for x in deferred["rows"]] == list(range(11732, 12520))
        and deferred["additional"] > 1500
        and deferred["stop"] == "screened"
        and deferred["remaining"] == 0 and sum(deferred["stops"].values()) == 788
    )


if __name__ == "__main__":
    import sys

    if "check" in sys.argv:
        check(inputs.cached_payload(OUT))
    else:
        if "publish" not in sys.argv:
            derive()
        if "prepare" in sys.argv:
            osm()
            ski()
            sheet_counts()
        publish()
