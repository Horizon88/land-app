"""Honshu evidence diagnostics. Read numbered lots and spatial codes only."""

from collections import Counter, defaultdict
import hashlib, json, os, zipfile
from pathlib import Path
import numpy as np
import shapely as sh
import snowrecon_honshu_ledger as l
from snowrecon_honshu_ledger import b, core, inputs

D = Path(os.environ.get("KOKUYU_CACHE", "/tmp/honshu-kokuyu2025"))
PREFS = "02 03 05 06 15 16 20 21".split()
PINS = "scripts/snowrecon_kokuyu2025_sources.json"


def read(name):
    return json.loads((D / name).read_bytes())


def save(name, obj):
    (D / name).write_text(l.encode(obj) + "\n")


def prefix(code, counts):
    pairs = b.pool(code, b.roads(l.region(code)), Counter())
    mask = sh.box(*sh.total_bounds([g for _, pair in pairs for _, g in pair])).buffer(0.001)
    trees = l.layers(code, mask)
    rows = []
    totals = Counter()
    for _, pair in pairs:
        flags = [l.a.classify(g, trees) for _, g in pair]
        reason = next(
            (k for k, f in [("national", "kokuyu"), ("farm", "farm")] if any(x[f] for x in flags)), None
        )
        if not reason and all(x["hoan"] for x in flags):
            reason = "no_base"
        totals[reason] += 1
        if reason in ("national", "farm"):
            lots = [l.parcel(p, g, x["hoan"]) for (p, g), x in zip(pair, flags)]
            rows.append(
                dict(code=code, key=l.fingerprint(code, lots), source="pair", stop=reason, parcels=lots)
            )
    if code in l.NEW_TOWNS:
        if len(pairs) != counts["screened"] or len(rows) + totals["no_base"] != counts.get(
            "forest_or_farm", 0
        ):
            raise ValueError((code, counts, totals))
    else:
        for k in ("national", "farm", "no_base"):
            if totals[k] != counts.get(k, 0):
                raise ValueError((code, counts, totals))
    print(code, totals, flush=True)
    save(code + ".pairs", rows)


def pairs():
    towns = inputs.cached_payload(inputs.HONSHU_PAIRS)["towns"]
    for code, t in towns.items():
        if t.get("pairs") and not (D / (code + ".pairs")).exists():
            prefix(code, t)
    l.climate.mesh()["sha256"].update(l.supplemental("G02-12"))
    for code in l.NEW_TOWNS:
        t = l.load(code + ".funnel")
        if t.get("pairs") and not (D / (code + ".pairs")).exists():
            prefix(code, t)


def labels_path(code):
    p = b.CACHE / (code + ".jsonl")
    return p if p.exists() else D / "p1" / (code + ".lots")


def sample(code):
    import heapq

    def candidates():
        with labels_path(code).open() as f:
            for line in f:
                p, w = json.loads(line)
                yield l.fingerprint(code, [p]), w

    smallest = heapq.nsmallest(50, candidates())
    if len(smallest) != 50:
        raise ValueError(code)
    save(code + ".sample", smallest)


def covers():
    grouped = defaultdict(list)
    for src, d in [
        ("corridor_a", l.load("a.json")),
        ("corridor_b", inputs.cached_payload(inputs.HONSHU_CORRIDORS_B)),
    ]:
        for r in d["corridors"]:
            if r["first_stop"] in ("national", "farm"):
                grouped[r["code"]].append(
                    dict(
                        code=r["code"], key=r["key"], source=src, stop=r["first_stop"], parcels=r["lot_cover"]
                    )
                )
    a = read("mojgaps.json")
    for r in a["corridors"] + a["resorts"]:
        for x in r["covers"]:
            if x["first_stop"] in ("national", "farm") and x["key"] != r.get("baseline"):
                grouped[r["code"]].append(
                    dict(
                        code=r["code"],
                        key=x["key"],
                        source="corridor_kbest" if "baseline" in r else "corridor_lift",
                        stop=x["first_stop"],
                        parcels=x["lots"],
                        low=r["low"],
                    )
                )
    for code, rows in grouped.items():
        want = {l.identity(code, p) for r in rows for p in r["parcels"]}
        found = {}
        with labels_path(code).open() as f:
            for line in f:
                p, w = json.loads(line)
                key = l.identity(code, p)
                if key in want:
                    if key in found:
                        raise ValueError("ambiguous MOJ label")
                    found[key] = l.parcel(p, sh.from_wkb(w))
        for r in rows:
            r["parcels"] = [found[l.identity(code, p)] for p in r["parcels"]]
        save(code + ".covers", rows)


def samples():
    towns = inputs.cached_payload(inputs.HONSHU_PAIRS)["towns"]
    codes = {c for c, t in towns.items() if t.get("national") or t.get("farm")}
    codes.update(c for c in l.NEW_TOWNS if l.load(c + ".funnel").get("pairs"))
    for code in sorted(codes | {p.stem for p in D.glob("*.covers")}):
        if not (D / (code + ".sample")).exists():
            sample(code)
        print(code, flush=True)


def mlit(pref, kind):
    name = f"{kind}-15_{pref}_GML.zip"
    return next(p for p in (b.CACHE / name, D / "p1" / name) if p.exists())


def crs(pref):
    return {"02": 6678, "03": 6678, "05": 6678, "06": 6678, "15": 6676, "16": 6675, "20": 6676, "21": 6675}[
        pref
    ]


def contract(value):
    # Spec §2.1 小班区画. Characters 11-14 encode 官行造林地.
    if not isinstance(value, str) or len(value) != 23 or not value.isascii() or not value.isdigit():
        raise ValueError("unexpected subcompartment key")
    return int(value[10:14]) != 0


def shapes(pref, kind):
    import pyogrio

    path = {"gis": D / (pref + ".zip"), "a45": D / f"A45-19_{pref}_GML.zip", "a13": mlit(pref, "A13")}[kind]
    suffix = {"gis": "小班区画.shp", "a45": ".shp", "a13": "08.shp"}[kind]
    with zipfile.ZipFile(path) as f:
        names = [n for n in f.namelist() if n.endswith(suffix)]
    if not names:
        raise ValueError(path)
    for n in names:
        meta, _, raw, fields = pyogrio.raw.read(
            f"/vsizip/{path.resolve()}/{n}", columns=["ID"] if kind == "gis" else [], encoding="cp932"
        )
        for start in range(0, len(raw), 1000):
            part = slice(start, start + 1000)
            gs = core.to_metres(sh.from_wkb(raw[part]), crs(pref), source=meta["crs"])
            flags = [contract(k) for k in fields[0][part]] if kind == "gis" else [False] * len(gs)
            for g, c in zip(gs, flags):
                if g is None or g.is_empty:
                    continue
                for segment in (g.geoms if g.geom_type == "MultiPolygon" else [g]):
                    yield segment, c


def index_files(pref):
    import struct

    for kind in ("gis", "a45", "a13"):
        out = D / f"{pref}.{kind}"
        if out.exists():
            continue
        tmp = out.with_suffix("." + kind + ".part")
        with tmp.open("wb") as f:
            for geom, flag in shapes(pref, kind):
                w = geom.wkb
                f.write(struct.pack("<I?", len(w), flag))
                f.write(w)
        tmp.rename(out)
        print(pref, kind, out.stat().st_size, flush=True)


class Forest:
    def __init__(self, gs, flags):
        self.tree = sh.STRtree(gs)
        self.flags = np.asarray(flags, dtype=bool)

    def local(self, g, margin):
        w, s, e, n = g.bounds
        box = sh.box(w - margin, s - margin, e + margin, n + margin)
        ids = self.tree.query(box)
        raw = self.tree.geometries.take(ids)
        try:
            parts = sh.clip_by_rect(raw, *box.bounds)
        except sh.errors.GEOSException:
            parts = sh.intersection(sh.buffer(raw, 0), box)
        valid = sh.is_valid(parts)
        parts[~valid] = sh.buffer(parts[~valid], 0)
        return sh.union_all(parts), parts[self.flags[ids]]

    def measure(self, g):
        poly, contracts = self.local(g, 11)
        hit = g.intersection(poly)
        flag = bool(sh.intersects(contracts, g.buffer(10)).any())
        return hit, flag

    def boundary(self, g):
        # Grow the window until the closest edge cannot have been created by clipping.
        nearest = self.tree.geometries[self.tree.nearest(g)]
        radius = max(50, g.distance(nearest) + 2)
        while radius < 300000:
            forest, _ = self.local(g, radius)
            if not forest.is_empty:
                line = sh.shortest_line(g, forest.boundary)
                if line.length < radius - 0.01:
                    return line
            radius *= 2
        raise ValueError("no boundary")


def forest(pref, kind):
    import struct

    gs = []
    flags = []
    with (D / f"{pref}.{kind}").open("rb") as f:
        while True:
            header = f.read(5)
            if not header:
                break
            size, flag = struct.unpack("<I?", header)
            gs.append(f.read(size))
            flags.append(flag)
    return Forest(sh.from_wkb(gs), flags)


def calibration(code, trees):
    sample = read(code + ".sample")
    edge = np.zeros(2)
    total = np.zeros(2)
    numer = np.zeros(2)
    denom = np.zeros(2)
    offsets = [[], []]
    for key, w in sample:
        g = core.to_metres(sh.from_wkb(w), crs(code[:2]))
        hits = [t.measure(g)[0] for t in trees]
        anchor = sh.get_point(trees[0].boundary(g.representative_point()), -1)
        window = anchor.buffer(100)
        near = [t.measure(window)[0] for t in trees]
        for i, t in enumerate(trees[1:]):
            edge[i] += near[0].intersection(near[i + 1]).area
            total[i] += near[0].union(near[i + 1]).area
            numer[i] += hits[0].intersection(hits[i + 1]).area
            denom[i] += hits[0].union(hits[i + 1]).area
            offsets[i].append(t.boundary(anchor).length)
    result = dict(
        n=len(sample), sample_sha256=hashlib.sha256(l.encode([k for k, _ in sample]).encode()).hexdigest()
    )
    for i, k in enumerate(("kokuyu2025", "a45")):
        result[k] = dict(
            iou=edge[i] / total[i],
            lot_iou=numer[i] / denom[i] if denom[i] else None,
            intersection_m2=numer[i],
            union_m2=denom[i],
            p50_m=float(np.median(offsets[i])),
            p90_m=float(np.percentile(offsets[i], 90)),
        )
    return result


def calibrate(pref):
    trees = [forest(pref, k) for k in ("a13", "gis", "a45")]
    for path in sorted(D.glob(pref + "*.sample")):
        code = path.stem
        if (D / (code + ".cal")).exists() and "lot_iou" in read(code + ".cal")["a45"]:
            continue
        row = calibration(code, trees)
        print(code, row, flush=True)
        save(code + ".cal", row)


def inventory(pref):
    result = []
    for pattern in (".pairs", ".covers", ".growth"):
        for p in sorted(D.glob(pref + "*" + pattern)):
            result.extend(read(p.name))
    for code in l.UNCAPPED:
        if code.startswith(pref):
            for r in l.load(code + ".tail"):
                if r["first_stop"] in ("national", "farm"):
                    result.append(
                        dict(
                            code=code, key=r["key"], source="tail", stop=r["first_stop"], parcels=r["parcels"]
                        )
                    )
    return result


def original():
    north = l.load("north.json")
    for rows in (
        north["data"]["rows"],
        north["data"]["alternatives"],
        north["extra"],
        l.load("snowbelt.json")["rows"],
    ):
        for r in rows:
            yield r


def depth(g, overlap):
    # Upper bound on maximum inward penetration into the parcel, to 1 cm.
    if not overlap.area:
        return 0
    lo = 0.0
    hi = max(np.ptp(np.array(g.bounds).reshape(2, 2), axis=0))
    while hi - lo > 0.01:
        m = (lo + hi) / 2
        if g.buffer(-m).intersects(overlap):
            lo = m
        else:
            hi = m
    return float(hi)


def evidence(g, trees):
    a13, nat, a45 = trees
    old = a13.measure(g)[0]
    hit, contract_flag = nat.measure(g)
    distance = nat.boundary(g).length
    return dict(
        area_m2=g.area,
        a13_m2=old.area,
        a13_fraction=old.area / g.area,
        a13_depth_upper_m=depth(g, old),
        kokuyu2025_m2=hit.area,
        kokuyu2025_depth_upper_m=depth(g, hit),
        boundary_m=distance,
        clear10=not hit.area and distance >= 10,
        contract_code_10m=contract_flag,
        a45_m2=a45.measure(g)[0].area,
    )


def lot_key(code, p):
    return l.fingerprint(code, [p])


def measure_pref(pref):
    trees = [forest(pref, k) for k in ("a13", "gis", "a45")]
    groups = defaultdict(dict)
    for r in inventory(pref) + list(original()):
        c = r["code"]
        if not c.startswith(pref):
            continue
        for p in r["parcels"]:
            groups[c].setdefault(lot_key(c, p), p)
    for c, lots in sorted(groups.items()):
        name = c + ".evidence"
        d = read(name) if (D / name).exists() else {}
        for k, p in lots.items():
            if k not in d:
                g = core.to_metres(l.geometry(p), crs(pref))
                d[k] = evidence(g, trees)
        save(name, d)
        print(c, len(d), flush=True)


def land(pref, mask):
    if pref in ("02", "03", "05"):
        return l.land_layers(pref, mask)
    zones = []
    for layer in ("A10", "A11", "A15", "W01", "W09"):
        name = {"W01": "W01-14.zip", "W09": "W09-05.zip"}.get(layer, f"{layer}-15_{pref}_GML.zip")
        path = D / "p1" / name
        if l.digest(path) != l.load("pinsA")[name]["sha256"]:
            raise ValueError(name)
        for props, g in b.batch.land.features(path, mask.bounds):
            if layer == "A15":
                kind = {"1": "wildlife", "2": "wildlife_special"}.get(props["A15_004"])
            elif layer.startswith("W"):
                kind = layer
            else:
                kind = b.batch.land.LAYERS[props["LAYER_NO"]]
            if kind and g.intersects(mask):
                zones.append((kind, "", g if g.is_valid else g.buffer(0)))
    return None, None, zones, sh.STRtree([g for _, _, g in zones]), None, None


def overlay(pref):
    rows = inventory(pref)
    name = pref + ".overlay"
    result = read(name) if (D / name).exists() else {}
    gs = {
        lot_key(r["code"], p): l.geometry(p)
        for r in rows
        for p in r["parcels"]
        if lot_key(r["code"], p) not in result
    }
    if not gs:
        return
    mask = sh.box(*sh.total_bounds(list(gs.values()))).buffer(0.001)
    farm = sh.STRtree([g for g, _ in b.batch.permits.features(mlit(pref, "A12"), mask)])
    hoan = sh.STRtree(b.load_kind(mlit(pref, "A13"), "hoan", mask, simplify=False, windowed=True))
    zones = land(pref, mask)
    if zones is None:
        raise ValueError("missing land " + pref)
    for k, g in gs.items():
        result[k] = dict(farm=b.hits(g, farm), protection=b.hits(g, hoan), land=b.batch.status(g, zones))
    save(name, result)
    print(pref, len(gs), flush=True)


def allowed(ev, cal):
    return dict(
        clear10=all(x["clear10"] for x in ev),
        no_contract_code=not any(x["contract_code_10m"] for x in ev),
        sliver=any(x["a13_m2"] > 0 for x in ev)
        and all(
            x["a13_fraction"] <= 0.02 and x["a13_depth_upper_m"] < cal["p90_m"] for x in ev if x["a13_m2"] > 0
        ),
        zero_a45=not any(x["a45_m2"] for x in ev),
        agreement_guard=not (cal["iou"] >= 0.95 and cal["p90_m"] <= 10),
    )


def base_gate(row, flags):
    farm = row["stop"] == "farm"
    if farm and not any(v["farm"] for v in flags):
        return "overlay_conflict"
    if not farm and any(v["farm"] for v in flags):
        return "farm"
    blocked = [v["farm"] or v["protection"] for v in flags]
    if all(blocked):
        return "no_base"
    if row["source"].startswith("corridor") and (
        not any(
            not flag and l.geometry(p).covers(sh.Point(row["low"]))
            for p, flag in zip(row["parcels"], blocked)
        )
        if "low" in row
        else blocked[0]
    ):
        return "low_lot_blocked"
    if any(v["land"] not in ("none", "notice") for v in flags):
        return "land"
    for p, flag in zip(row["parcels"], blocked):
        p["through"] = flag
    if l.union([p for p in row["parcels"] if not p["through"]]).geom_type != "Polygon":
        return "disconnected_base"
    return None


def screen(pref):
    rows = inventory(pref)
    if not rows:
        return []
    lookup = {}
    overlay_values = read(pref + ".overlay")
    decisions = []
    for r in rows:
        code = r["code"]
        keys = [lot_key(code, p) for p in r["parcels"]]
        if code not in lookup:
            lookup[code] = read(code + ".evidence")
        evidence = lookup[code]
        ev = [evidence[k] for k in keys]
        flags = [overlay_values[k] for k in keys]
        cal = read(code + ".cal")["kokuyu2025"]
        conditions = allowed(ev, cal)
        if r["stop"] == "national":
            reason = next((k for k, v in conditions.items() if not v), None)
        else:
            reason = (
                "national"
                if any(x["a13_m2"] > 0 or x["kokuyu2025_m2"] > 0 or x["contract_code_10m"] for x in ev)
                else None
            )
        reason = reason or base_gate(r, flags)
        decisions.append(dict(r, lot_keys=keys, conditions=conditions, flags=flags, first_stop=reason))
    return decisions


def terrain(row):
    g = l.union(row["parcels"])
    base = l.union([p for p in row["parcels"] if not p["through"]])
    l.lidar.prefetch(g)
    result = dict(dem=None, low=None, relief_m=None, median_m=None, p25_m=None, max_steep_m=None, tiles=[])
    for z, layer, step in ((17, "dem1a_png", 3), (15, "dem5a_png", 5)):
        result["tiles"].extend(sorted(layer + "-" + key.replace("/", "-") + ".png" for key in l.tiles(g, z)))
        source = l.lidar.surface(g, layer)
        if source[2] != 1:
            continue
        grid, dst, inside = l.lidar.resample(g, *source[:2], step)
        if not inside.any() or not np.isfinite(grid[inside]).all():
            continue
        y, x = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)
        point = core.from_metres(sh.Point(dst * (x + 0.5, y + 0.5)), core.local_crs(g))
        stats = l.lidar.msr(g, source=source)
        result.update(
            dem="DEM1A" if z == 17 else "DEM5A",
            low=list(point.coords[0]),
            low_on_base=base.covers(point),
            relief_m=float(np.ptp(grid[inside])),
        )
        if stats:
            result.update(
                median_m=stats["return_msr"]["median"],
                p25_m=stats["return_msr"]["p25"],
                max_steep_m=stats["steep_msr"]["max"],
            )
        break
    save(row["key"] + ".terrain", result)
    print(row["code"], row["stop"], result["dem"], result["relief_m"], result["median_m"], flush=True)


def terrain_pref(pref):
    for row in screen(pref):
        if not row["first_stop"] and not (D / (row["key"] + ".terrain")).exists():
            terrain(row)


def growth(code):
    seeds = [
        r
        for r in original()
        if r["code"] == code
        and any(r.get("growth", {}).get("stops", {}).get(k) for k in ("farm", "national"))
    ]
    if not seeds:
        return
    labels, index = l.lot_index(code)
    rows = []
    for seed in seeds:
        _, stops = l.additions(seed, labels, index, rows)
        for k in ("farm", "national"):
            if stops[k] != seed["growth"]["stops"].get(k, 0):
                raise ValueError((code, k, stops))
    save(code + ".growth", rows)
    print(code, len(rows), flush=True)


def gaps(pref):
    tree = forest(pref, "gis")
    rows = []
    for source in (l.load("a.json"), inputs.cached_payload(inputs.HONSHU_CORRIDORS_B)):
        for r in source["corridors"]:
            if r["first_stop"] != "no_low_lot" or not r["code"].startswith(pref):
                continue
            point = core.to_metres(sh.Point(r["low"]), crs(pref))
            part, contracts = tree.local(point, 11)
            rows.append(
                dict(
                    code=r["code"],
                    low=r["low"],
                    national=part.covers(point),
                    contract_code=bool(sh.covers(contracts, point).any()),
                )
            )
    save(pref + ".gaps", rows)


def decision_groups():
    result = []
    for pref in PREFS:
        result.extend(screen(pref))
    return result


def iwate():
    import snowrecon_iwate_p2 as iw

    towns = inputs.cached_payload(inputs.IWATE_P2)["towns"]
    groups = defaultdict(dict)
    for r in screen("03"):
        if r["first_stop"]:
            continue
        for k, p in zip(r["lot_keys"], r["parcels"]):
            groups[r["code"]][k] = l.geometry(p)
    result = {}
    for code, lots in groups.items():
        if code not in towns:
            raise ValueError(code)
        result.update(iw.lot_evidence(code, lots, l.CACHE, towns[code]))
    save("iwate", result)


def snow_tables(points):
    cells = {l.climate.mesh_code(*p[::-1]) for p in points}
    result = []
    for edition, source in (("G02-12", l.climate.mesh()), ("G02-22", l.a.read(inputs.G02_22))):
        pins = {**source["sha256"], **l.supplemental(edition)}
        result.append(l.climate.load_mesh(cells, pins, source=edition))
    return result


def downstream(r, values, roads, depths, iw):
    t = {k: v for k, v in values.items() if k != "tiles"}
    point = t["low"]
    cell = l.climate.mesh_code(*point[::-1]) if point else None
    cm = depths[0].get(cell)
    v1, v2 = l.thresholds(cm)
    extra = dict(snow_v1=v1, snow_v2=v2, gates={}, first_stop="diagnostic")
    l.climate_record(extra, depths[1].get(cell))
    road = roads[r["key"]] if point else None
    t.update({k: v for k, v in extra.items() if k.startswith("snow_g02_")})
    t.update(snow_g02_12_cm=cm, road_m=road, p2="n/a")
    if r["code"].startswith("03"):
        t["p2"] = "block" if any(iw[k][0] == "block" for k in r["lot_keys"]) else "hold"
    checks = [
        (t["dem"] is None, "no_dem"),
        (not t.get("low_on_base"), "low_outside_base"),
        (t["median_m"] is None, "incomplete_grids"),
        (t["max_steep_m"] is not None and t["max_steep_m"] >= 100, "steep"),
        (road is None or road > 1000, "road"),
        (t["snow_g02_22_v2"] == "fail", "snow"),
        (t["p2"] == "block", "p2_block"),
        (t["dem"] != "DEM1A", "provisional_dem"),
    ]
    reason = next((k for test, k in checks if test), None)
    vertical = l.vertical_tier(t["relief_m"], t["median_m"], t["p25_m"])
    if not reason and vertical["tier"] == "fail":
        reason = "relief" if t["relief_m"] < 150 else "return" if t["median_m"] < 150 else "p25"
    if not reason and t["snow_g02_22_v2"] != "pass":
        reason = "snow_unverified"
    t.update(
        label=vertical["label"] if not reason else None,
        shortfall_m=vertical["shortfall_m"] if not reason else None,
        snow_status="fail" if t["snow_g02_22_v2"] == "fail" else "unverified",
    )
    return reason or "pending_acceptance", t


CREDIT = {
    "source": "林野庁 国有林GISデータ 2025年度版",
    "url": "https://www.geospatial.jp/ckan/dataset/5eaf3f41-1a61-44b9-8155-fa46eb375a58",
    "license": "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0",
    "processing": "Edited by SnowRecon. No Forestry Agency endorsement. Indicative mapping only, no title, access or surveyed boundaries.",
    "fields": "Aggregates and per-lot flags or distances only. No national polygons.",
}


def gap_results(a):
    def key(r):
        return r["code"], *r["low"]

    rows = [r for p in PREFS for r in read(p + ".gaps")]
    classes = {key(r): r["category"] for r in a["gaps"]}
    if (
        len(classes) != 408
        or set(classes) != {key(r) for r in rows}
        or len(rows) != 408
        or Counter(classes.values()) != a["counts"]
    ):
        raise ValueError("incomplete gap crosswalk")
    return [r for r in rows if classes[key(r)] == "d"]


def lot_result(ev):
    return dict(
        kokuyu2025=dict(
            overlap=ev["kokuyu2025_m2"] > 0,
            depth_upper_m=ev["kokuyu2025_depth_upper_m"],
            boundary_m=ev["boundary_m"],
            clear10=ev["clear10"],
            contract_code_10m=ev["contract_code_10m"],
        ),
        a13_08_sliver={
            k: ev[k] for k in ("area_m2", "a13_m2", "a13_fraction", "a13_depth_upper_m", "a45_m2")
        },
    )


def road_distances():
    rows = decision_groups()
    for region in ("tohoku", "chubu"):
        roads = b.roads(region)
        result = {}
        for r in rows:
            if r["first_stop"] or l.region(r["code"]) != region:
                continue
            point = read(r["key"] + ".terrain")["low"]
            if point:
                a = b.batch.access(point, roads, details=True)
                result[r["key"]] = a and a["distance_m"]
        save(region + ".road", result)


def assemble():
    a = read("mojgaps.json")
    lots = {k: lot_result(v) for p in sorted(D.glob("*.evidence")) for k, v in read(p.name).items()}
    ledger = {r["key"]: [lot_key(r["code"], p) for p in r["parcels"]] for r in original()}
    towns = {p.stem: read(p.name) for p in D.glob("*.cal")}
    iw = read("iwate")
    roads = {region: read(region + ".road") for region in ("tohoku", "chubu")}
    rows = decision_groups()
    terrains = {r["key"]: read(r["key"] + ".terrain") for r in rows if not r["first_stop"]}
    depths = snow_tables([t["low"] for t in terrains.values() if t["low"]])
    counts = defaultdict(Counter)
    results = []
    for r in rows:
        reason = r["first_stop"]
        t = None
        if not reason:
            reason, t = downstream(r, terrains[r["key"]], roads[l.region(r["code"])], depths, iw)
        lane = "farm_skiover" if r["stop"] == "farm" else "national_resolved"
        counts[lane][reason] += 1
        row = {k: r[k] for k in ("source", "seed", "key", "code", "lot_keys", "flags", "stop") if k in r}
        row.update(
            tested_lane=lane, first_stop=reason, terrain=t, tier="hold" if reason == "pending_acceptance" else "fail"
        )
        if r["stop"] == "national":
            row.update(conditions=r["conditions"], p90_m=towns[r["code"]]["kokuyu2025"]["p90_m"])
        results.append(row)
    if Counter(r["stop"] for r in results) != {"national": 654, "farm": 630}:
        raise ValueError("changed stop inventory")
    print(counts, len(ledger), len(lots), flush=True)
    save(
        "public.json",
        dict(
            credit=CREDIT,
            status="pending acceptance",
            registry="hold",
            contract_scope="Mapped national polygons block including contract land. 官行造林地 code checked. Separate 部分林 status unresolved.",
            towns=towns,
            lots=lots,
            ledger=ledger,
            counts=counts,
            diagnostics=results,
            no_sheet=gap_results(a),
            mojgaps=l.mojgaps_summary(a),
        ),
    )


def verify(pins):
    l.check_files({n: v["sha256"] for n, v in pins["archives"].items()}, D)
    for name, h in pins["prior"].items():
        path = next(p / name for p in (b.CACHE, D / "p1") if (p / name).exists())
        if l.digest(path) != h:
            raise ValueError("changed prior input " + name)
    l.check_files(pins["terrain"], Path(os.environ["SNOWRECON_DEM_CACHE"]))


def publish():
    pins = l.a.read(PINS)
    l.check_files(pins["cache"], D)
    data = read("public.json")
    l.check_sources()
    if data["mojgaps"] != l.mojgaps_summary(read("mojgaps.json")):
        raise ValueError("changed gap summary")
    (inputs.ROOT / inputs.KOKUYU_2025).write_text(l.encode(inputs.stamped(inputs.KOKUYU_2025, data)) + "\n")
    l.publish()


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("verify", "inventory", "measure", "terrain", "assemble", "publish"))
    args = parser.parse_args()
    if args.step == "publish":
        return publish()
    pins = l.a.read(PINS)
    if args.step == "verify":
        return verify(pins)
    l.check_files({"mojgaps.json": pins["cache"]["mojgaps.json"]}, D)
    if args.step == "inventory":
        pairs()
        covers()
        samples()
        for c in sorted({r["code"] for r in original()}):
            growth(c)
    elif args.step == "measure":
        l.check_files({n: v["sha256"] for n, v in pins["archives"].items()}, D)
        for pref in PREFS:
            index_files(pref)
            calibrate(pref)
            measure_pref(pref)
            if inventory(pref):
                overlay(pref)
            gaps(pref)
    elif args.step == "terrain":
        for pref in PREFS:
            terrain_pref(pref)
        iwate()
        road_distances()
    else:
        assemble()


if __name__ == "__main__":
    main()
