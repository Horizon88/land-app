"""Grow edge-connected private parcels using the originating plot's R0 fit."""

from contextlib import contextmanager
from rasterio.warp import aligned_target, calculate_default_transform
from rasterio.transform import array_bounds
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from types import SimpleNamespace
import hashlib, json, re, shutil, subprocess, sys

import numpy as np
import shapely as sh
from shapely.ops import transform

import snowrecon_clearwater_mt as sweep
import snowrecon_id_sweep as ids
import snowrecon_mtidwy_recovery as recovery
from snowrecon_mtid_gaps import GAPS
from snowrecon_wyoming import WY
from snowrecon_clearwater_mt import mt, us, swan, belt, c
from snowrecon_inputs import stamped, payload

ROOT = recovery.ROOT
OUT = c.OUT.parent / "mtidwy-assemblies"
WORK = mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/mtidwy-assemblies/index.json"
PIN = "f7525be987af44b669c6c12f73f2c7f7b81a6552"
DECKS = "clearwater id-sweep mtid-gaps payette wy-sweep panhandle wave2 swan-bigbelt garnet bigbelt-seam bitterroot".split()
MAX_PARTS = 5
EDGE = 20
read = recovery.read


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def disk():
    free = shutil.disk_usage(ROOT).free
    used = sum(f.stat().st_size for f in WORK.glob("*") if f.is_file())
    if used > 2 * 2**30:
        raise RuntimeError("Scratch limit")
    return free, used


def deck(key):
    if key == "wy-sweep":
        # The #217 index contains the WY and southern ID cards together.
        return json.loads(
            subprocess.check_output(
                ["git", "show", PIN + ":docs/snowrecon_us/wy-sweep/index.json"], cwd=ROOT
            )
        )["rows"]
    if key == "bitterroot":
        return read(ROOT / "docs/bitterroot/index.json")["rows"]
    return read(c.OUT.parent / key / ("plots.json" if key == "wave2" else "index.json"))["rows"]


def members(r):
    return tuple(sorted(r["ids"] if "ids" in r else (s.strip() for s in r["parcel"].split("+"))))


def identity(r):
    return r.get("snowrecon_id") or "BR-" + "-".join(r["ids"])


def verdict(r):
    a = r.get("calibration", r)
    return dict(
        id=identity(r),
        tier=a["tier"],
        binding_gate=a["binding_gate"],
        passed=r["passed"],
        floor_m=a["floor_m"],
    )


def excluded(v):
    if v["floor_m"] is None:
        return "missing fit"
    if v["binding_gate"] in ("floor", "steep"):
        return v["binding_gate"]
    if v["tier"] in ("near", "discretion"):
        return None
    if v["tier"] == "fail" and v["binding_gate"] in ("intermediate", "capacity", "vertical"):
        return None
    return v["tier"]


def seeds():
    free, _ = disk()
    rows = []
    decision_hashes = {}
    todo = {}
    for key in DECKS:
        data = deck(key)
        decision_hashes[key] = digest([verdict(r) for r in data])
        for r in data:
            v = verdict(r)
            reason = excluded(v)
            rows.append(dict(deck=key, excluded=reason, **v))
            if not reason:
                if key == "bitterroot" or v["id"] in todo:
                    raise ValueError(v)
                todo[v["id"]] = r
    count = Counter(x["deck"] for x in rows if not x["excluded"])
    mt.save(
        OUT / "seeds.json",
        dict(
            rows=rows,
            decisions=decision_hashes,
            counts=count,
            wy_pin=PIN,
            bitterroot_missing_fit=sum(x["deck"] == "bitterroot" and x["floor_m"] is None for x in rows),
        ),
    )
    plan = []
    for id, r in todo.items():
        region = sh.geometry.shape(r["geometry"])
        tiles = list(mt.tiles(region.buffer(0.025).bounds))
        plan.append(
            dict(id=id, tiles=tiles, missing=[t for t in tiles if recovery.tile(t).startswith("/vsicurl/")])
        )
    mt.save(OUT / "plan.json", dict(free_before=free, cached_only=free < 5 * 2**30, rows=plan))
    print(count, len(todo), flush=True)


def targets():
    table = read(OUT / "seeds.json")
    for key in DECKS:
        data = deck(key)
        if digest([verdict(r) for r in data]) != table["decisions"][key]:
            raise ValueError("Seed drift")
        for r in data:
            if not excluded(verdict(r)):
                yield key, r


def service(state, county):
    if state == "MT":
        return swan.DNRC, sweep.FIELDS
    if state == "WY":
        return WY, recovery.FIELDS["wy"]
    if state != "ID":
        raise ValueError(state)
    if county in GAPS:
        return GAPS[county]
    spec = read(ids.OUT / "sources.json")[county]
    url, fields = ids.STATE if spec["layer"] == "state" else ids.LOCAL[county]
    if fields != spec["outFields"] or fields != recovery.allowed("id", county):
        raise ValueError("County fields")
    return url, fields


def page(r):
    return WORK / (digest(identity(r)) + ".json")


def checked(features, fields):
    if any(
        set(f) != {"geometry", "properties"} or set(f["properties"]) != set(fields.split(","))
        for f in features
    ):
        raise ValueError("Unexpected source schema")
    return features


def acquire(item):
    _, r = item
    county, state = r["area"].rsplit(", ", 1)
    url, fields = service(state, county)
    p = page(r)
    if p.exists():
        checked(read(p), fields)
        return
    if disk()[0] < 5 * 2**30 and not read(OUT / "plan.json")["cached_only"]:
        raise RuntimeError("Free space below guard")
    # A two-kilometre envelope admits adjoining sections beyond the original high mask.
    b = transform(mt.inverse, swan.project(r["geometry"]).buffer(2000)).bounds
    params = dict(
        geometryType="esriGeometryEnvelope", geometry=",".join(map(str, b)), inSR=4326, outSR=4326
    )
    where = f"County='{county}'" if fields == ids.STATE[1] else "1=1"

    def get(**kw):
        return ids.query(url, fields, where, kw)

    count = get(**params, f="json", returnCountOnly="true")["count"]
    keys = sorted(get(**params, f="json", returnIdsOnly="true")["objectIds"] or [])
    if len(set(keys)) != count:
        raise ValueError("Count mismatch")
    features = []
    for i in range(0, count, 400):
        chunks = get(
            f="geojson",
            outSR=4326,
            objectIds=",".join(map(str, keys[i : i + 400])),
            outFields=fields,
            geometryPrecision=8,
        )["features"]
        features += checked(
            [dict(properties=f["properties"], geometry=f["geometry"]) for f in chunks], fields
        )
    if len(features) != count:
        raise ValueError("Page mismatch")
    mt.save(p, features)
    print(identity(r), count, flush=True)


def fetch():
    WORK.mkdir(parents=True, exist_ok=True)
    plan = read(OUT / "plan.json")
    pending = {x["id"] for x in plan["rows"] if x["missing"] and plan["cached_only"]}
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(acquire, (item for item in targets() if identity(item[1]) not in pending)))


def shared(a, b):
    if not a.touches(b):
        return 0.0
    return float(a.boundary.intersection(b.boundary).length)


def edge(p, tree):
    hits = tree.query(p, predicate="touches")
    return float(sh.union_all([p.boundary.intersection(tree.geometries[i].boundary) for i in hits]).length)


def connections(group, polys):
    links = []
    for i, left in enumerate(group):
        for right in group[i + 1 :]:
            length = shared(polys[left], polys[right])
            if length >= EDGE:
                links.append(dict(left=left, right=right, m=length))
    return links


def connected(group, links):
    reached = {group[0]}
    for _ in group:
        for x in links:
            pair = {x["left"], x["right"]}
            if x["m"] >= EDGE and reached & pair:
                reached.update(pair)
    return reached == set(group)


def grow(seed, polys, eligible, frontage, near=lambda k: False):
    """Branch once per eligible first addition, then prioritize forest contact."""
    if not seed or len(seed) >= MAX_PARTS or any(k not in polys or not eligible(k) for k in seed):
        return
    if not connected(seed, connections(seed, polys)):
        return
    tree = sh.STRtree(list(polys.values()))
    keys = list(polys)

    @lru_cache(None)
    def adjacent(key):
        p = polys[key]
        return {
            keys[j]: m
            for j in tree.query(p, predicate="touches")
            if (m := shared(p, tree.geometries[j])) >= EDGE and eligible(keys[j])
        }

    def choices(group):
        length = Counter()
        for k in group:
            length.update(adjacent(k))
        base = sh.union_all([polys[k] for k in group])
        possible = [k for k in length if k not in group and base.touches(polys[k])]
        return sorted(possible, key=lambda k: (-frontage(k), -int(near(k)), -length[k], -polys[k].area, k))

    seen = set()
    for first in choices(seed):
        group = tuple(sorted((*seed, first)))
        while group not in seen:
            seen.add(group)
            yield group
            if len(group) >= MAX_PARTS:
                break
            options = choices(group)
            if not options:
                break
            group = tuple(sorted((*group, options[0])))


def inventory(r):
    county, state = r["area"].rsplit(", ", 1)
    _, fields = service(state, county)
    first = fields.split(",")[0]
    parts = defaultdict(dict)
    pattern = {"MT": "[0-9]{17}", "ID": recovery.PATTERN, "WY": "[0-9]{14}"}[state]
    for f in checked(read(page(r)), fields):
        a = f["properties"]
        pid = str(a[first] or "").strip()
        if not re.fullmatch(pattern, pid) or not f["geometry"]:
            continue
        parts[pid][digest(f)] = f
    polys = {}
    attributes = {}
    for pid, variants in parts.items():
        if len(variants) != 1:
            continue
        f = next(iter(variants.values()))
        g = sh.geometry.shape(f["geometry"])
        if g.geom_type != "Polygon" or g.is_empty or not g.is_valid:
            continue
        p = swan.project(g)
        if p.geom_type != "Polygon":
            continue
        polys[pid] = p
        attributes[pid] = f["properties"]
    return polys, attributes


def prior():
    seen = {}
    passes = {}
    # Include older Western plots even when they are not expansion seeds.
    sources = [deck(k) for k in DECKS if k != "bitterroot"]
    for path in [
        ROOT / "docs/snowrecon_inholdings.json",
        *(
            c.OUT.parent / d
            for d in (
                "bear-river/plots.json",
                "wyoming/screen.json",
                "wy-ranch/index.json",
                "swmt/index.json",
                "mtidwy-recovery/index.json",
            )
        ),
    ]:
        if path.exists():
            sources.append(read(path)["rows"])
    for rows in sources:
        for r in rows:
            if "parcel" not in r or not r.get("snowrecon_id"):
                continue
            group = members(r)
            seen[group] = identity(r)
            if r["passed"]:
                passes[group] = identity(r)
    return seen, passes


def existing(group, seen, passes):
    return sorted(
        {id for k, id in passes.items() if set(k) <= set(group)}
        | ({seen[group]} if group in seen else set())
    )


def graph():
    seen, passes = prior()
    work = {}
    used = set()
    plan = read(OUT / "plan.json")
    pending = {x["id"] for x in plan["rows"] if x["missing"] and plan["cached_only"]}
    jobs = list(targets())
    for state in ("MT", "ID", "WY"):
        public, forest, tribes = recovery.context(state)
        for key, r in jobs:
            county, code = r["area"].rsplit(", ", 1)
            if code != state:
                continue
            id = identity(r)
            run = work[id] = dict(deck=key, groups=[], also_in=[], repeated=0, reason=None)
            if id in pending:
                run["reason"] = "uncached"
                continue
            polys, attrs = inventory(r)
            seed = members(r)
            if not set(seed) <= polys.keys():
                run["reason"] = "missing, multipart or ambiguous key"
                continue
            base = sh.union_all([polys[k] for k in seed])
            if base.geom_type != "Polygon" or not connected(seed, connections(seed, polys)):
                run["reason"] = "disconnected seed"
                continue
            if base.symmetric_difference(swan.project(r["geometry"])).area / base.area > 0.001:
                run["reason"] = "source changed"
                continue

            @lru_cache(None)
            def eligible(k):
                p = polys[k]
                a = attrs[k]
                if recovery.exclusion(p, a, state):
                    return False
                if state == "WY" and (a.get("jurisdicti") or "").upper() != county.upper():
                    return False
                if a.get("County", county) != county:
                    return False
                return recovery.counties(state.lower())[county][1].covers(
                    sh.Point(*mt.inverse(p.centroid.x, p.centroid.y))
                )

            @lru_cache(None)
            def frontage(k):
                return edge(polys[k], forest)

            if not all(eligible(k) for k in seed):
                run["reason"] = "private or county check"
                continue

            @lru_cache(None)
            def near(k):
                return len(forest.query(polys[k], predicate="dwithin", distance=50)) > 0

            for group in grow(seed, polys, eligible, frontage, near):
                refs = existing(group, seen, passes)
                if refs:
                    run["also_in"].append(dict(parcels=group, ids=refs))
                    continue
                if group in used:
                    run["repeated"] += 1
                    continue
                p = sh.union_all([polys[k] for k in group])
                if p.geom_type != "Polygon" or not p.is_valid:
                    continue
                length = edge(p, public)
                used.add(group)
                run["groups"].append(
                    dict(
                        parcels=group,
                        links=connections(group, polys),
                        m2=p.area,
                        public_shared_m=length,
                        usfs_shared_m=edge(p, forest),
                        boundary_m=p.length,
                        inholding=length >= 0.75 * p.length,
                        public_adjacent=bool(len(public.query(p, predicate="dwithin", distance=50))),
                        usfs_adjacent=bool(len(forest.query(p, predicate="dwithin", distance=50))),
                        public_crossed=False,
                        tribal_crossed=False,
                    )
                )
            if not run["groups"]:
                run["reason"] = "no new contiguous unit"
            print(state, id, len(run["groups"]), len(run["also_in"]), flush=True)
        recovery.context.cache_clear()
        del public, forest, tribes
    mt.save(WORK / "graph.json", work)
    print(Counter(x["reason"] for x in work.values()), len(used))


def aligned(source, **kwargs):
    """Snap the shared 10 m bilinear projection to a common grid across seeds."""
    height, width = source.shape
    bounds = array_bounds(height, width, kwargs["src_transform"])
    res = kwargs.pop("dst_resolution")
    t, w, h = calculate_default_transform(
        kwargs["src_crs"], kwargs["dst_crs"], width, height, *bounds, resolution=res
    )
    grid, w, h = aligned_target(t, w, h, res)
    return mt.reproject(source, destination=np.empty((h, w), source.dtype), dst_transform=grid, **kwargs)


terrain = contextmanager(
    ids.configured(recovery.terrain.__wrapped__, mt=SimpleNamespace(**dict(vars(mt), reproject=aligned)))
)


def route(ds, p, group, r, tree):
    # terrain() uses its coordinate arguments only for the SNOTEL fit.
    # Reproduce the seed fit, but position and measure the new polygon itself.
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    t = belt.west.terrain(ds, p, r["lat"], r["lon"])
    if t["calibration"]["floor_m"] != r["floor_m"]:
        raise ValueError("R0 provenance")
    road = p.distance(tree.geometries[tree.nearest(p)])
    row = dict(
        deck="west-us",
        zone=r["zone"],
        area=r["area"],
        parcel=" + ".join(group["parcels"]),
        snowrecon_id="ASM-" + r["area"][-2:] + "-" + digest(group["parcels"])[:16].upper(),
        lat=lat,
        lon=lon,
        m2=p.area,
        road_m=road,
        public_adjacent=group["public_adjacent"],
        usfs_adjacent=group["usfs_adjacent"],
        station=r["station"],
        pilot_storm_days=r["pilot_storm_days"],
        usfs_shared_m=group["usfs_shared_m"],
        public_shared_m=group["public_shared_m"],
        inholding=group["inholding"],
        seed=identity(r),
        winter_status="unknown",
        **t,
    )
    belt.west.rank(row)  # shared apply -> evaluate, with the unrounded terrain
    row.update(tier=row["calibration"]["tier"], binding_gate=row["calibration"]["binding_gate"])
    return row


def result_path(id):
    return WORK / ("run-" + digest(id) + ".json")


def run():
    runs = read(WORK / "graph.json")
    plan = read(OUT / "plan.json")

    def priority(pair):
        key, r = pair
        return (
            bool(next(x["missing"] for x in plan["rows"] if x["id"] == identity(r))),
            int(r["lat"]),
            int(r["lon"]),
        )

    for key, r in sorted(targets(), key=priority):
        id = identity(r)
        groups = runs[id]["groups"]
        if not groups:
            continue
        if disk()[0] < 5 * 2**30 and not plan["cached_only"]:
            raise RuntimeError("Disk guard")
        path = result_path(id)
        sig = digest(["aligned", r, groups, us.CFG])
        if path.exists() and read(path)["signature"] == sig:
            continue
        polys, _ = inventory(r)
        footprint = sh.box(*sh.total_bounds([polys[k] for g in groups for k in g["parcels"]]))
        area = transform(mt.inverse, footprint).envelope
        if plan["cached_only"] and any(
            recovery.tile(t).startswith("/vsicurl/") for t in mt.tiles(area.bounds)
        ):
            entry = next(x for x in plan["rows"] if x["id"] == id)
            entry["tiles"] = list(mt.tiles(area.bounds))
            entry["missing"] = [t for t in entry["tiles"] if recovery.tile(t).startswith("/vsicurl/")]
            runs[id].update(groups=[], reason="uncached")
            mt.save(OUT / "plan.json", plan)
            mt.save(WORK / "graph.json", runs)
            continue
        codes = [
            code
            for code, g in recovery.counties(r["area"][-2:].lower()).values()
            if g.intersects(area.buffer(0.025))
        ]
        tree = c.roads(area, codes)
        rows = []
        print("start", id, len(groups), area.bounds, flush=True)
        with terrain(area) as ds:
            for group in groups:
                p = sh.union_all([polys[k] for k in group["parcels"]])
                rows.append(route(ds, p, group, r, tree))
        mt.save(path, dict(signature=sig, rows=rows))
        print("done", id, Counter(x["tier"] for x in rows), flush=True)


def sites(records):
    return swan.pass_sites([dict(r, parcel="+".join(members(r))) for r in records])


def tally(records):
    return dict(
        assemblies=len(records),
        routed=len(records),
        tiers={t: sum(r["tier"] == t for r in records) for t in swan.TIERS},
        binding=Counter(r["binding_gate"] for r in records if not r["passed"]),
        passes=sum(r["passed"] for r in records),
        distinct_pass_sites=len(sites(records)),
        usfs_shared_m=sum(r["usfs_shared_m"] for r in records),
        usfs_shared_count=sum(r["usfs_shared_m"] > 0 for r in records),
        usfs_adjacent=sum(r["usfs_adjacent"] for r in records),
        inholding=sum(r["inholding"] for r in records),
    )


def outline(p):
    return transform(mt.inverse, p).__geo_interface__


def publish():
    runs = read(WORK / "graph.json")
    complete = []
    rows = []
    contexts = {}
    shapes = {}
    windows = {}
    also = {}
    for key, r in targets():
        id = identity(r)
        batch = runs[id]
        groups = batch["groups"]
        if batch["also_in"]:
            also[id] = batch["also_in"]
        decisions = []
        if groups:
            result = read(result_path(id))
            if result["signature"] != digest(["aligned", r, groups, us.CFG]) or len(groups) != len(
                result["rows"]
            ):
                raise ValueError("Incomplete run")
            polys, _ = inventory(r)
            best_fail = None
            for group, row in zip(groups, result["rows"]):
                if tuple(group["parcels"]) != members(row):
                    raise ValueError("Wrong geometry")
                record = dict(
                    group,
                    **{
                        k: row[k]
                        for k in (
                            "snowrecon_id",
                            "parcel",
                            "area",
                            "lat",
                            "lon",
                            "seed",
                            "tier",
                            "binding_gate",
                            "passed",
                            "drop",
                            "floor_m",
                            "road_m",
                            "return_15_25_m",
                            "vert_above_snowline_m",
                        )
                    },
                    gates=row["calibration"]["gates"],
                )
                decisions.append(record)
                for k in group["parcels"]:
                    if k not in shapes:
                        shapes[k] = outline(polys[k])
                if row["tier"] == "fail":
                    if best_fail is None or row["score"] > best_fail["score"]:
                        best_fail = row
            cards = [row for row in result["rows"] if row["tier"] != "fail"]
            if best_fail:
                cards.append(best_fail)
            cover = []
            for row in cards:
                p = sh.union_all([polys[k] for k in members(row)])
                row["geometry"] = outline(p)
                cover.append(p)
                rows.append(row)
            # Share one anonymous clipped line layer per seed. Member boundaries
            # stay in this layer so adjoining cadastral sections remain visible.
            region = sh.union_all(cover).envelope
            lines = swan.neighbors(list(polys.items()), [], region)
            contexts[id] = lines
        windows[id] = dict(
            deck=key,
            reason=batch["reason"],
            prior=len(batch["also_in"]),
            repeated=batch["repeated"],
            **tally(decisions),
        )
        complete.extend(decisions)
    rows.sort(
        key=lambda r: (
            swan.TIERS.index(r["tier"]),
            -r["usfs_shared_m"],
            -int(r["usfs_adjacent"]),
            -r["score"],
            identity(r),
        )
    )
    stats = tally(complete)
    plan = read(OUT / "plan.json")
    free, peak = disk()
    report = dict(
        windows=windows,
        totals=stats,
        seeds=len(windows),
        prior=sum(len(a) for a in also.values()),
        new_ids=len(complete),
        also_in=also,
        screened=len(complete),
        sites=sites(rows),
        published=len(rows),
        passes=stats["passes"],
        distinct_pass_sites=stats["distinct_pass_sites"],
        tiers=stats["tiers"],
        free_before=plan["free_before"],
        free_after=free,
        scratch_bytes=peak,
    )
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "assemblies.json", dict(rows=complete, parcels=shapes))
    mt.save(
        OUT / "index.json",
        stamped(
            PRODUCT,
            dict(
                rows=rows,
                contexts=contexts,
                passes=report["passes"],
                screened=len(complete),
                distinct_pass_sites=report["distinct_pass_sites"],
            ),
        ),
    )
    print(stats, "published", len(rows), flush=True)


def check_geometry(folder=OUT):
    audit = read(folder / "assemblies.json")
    live = read(folder / "index.json")
    parts = {k: swan.project(g) for k, g in audit["parcels"].items()}
    cards = {identity(r): r for r in live["rows"]}
    recovery.check_geometry([dict(r, neighbors=live["contexts"][r["seed"]]) for r in cards.values()])
    for r in audit["rows"]:
        group = r["parcels"]
        links = connections(group, parts)
        p = sh.union_all([parts[k] for k in group])
        lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
        if (
            not 2 <= len(set(group)) <= MAX_PARTS
            or list(members(r)) != group
            or not connected(group, links)
            or len(links) != len(r["links"])
            or any(
                a["left"] != b["left"] or a["right"] != b["right"] or abs(a["m"] - b["m"]) > 0.001
                for a, b in zip(links, r["links"])
            )
            or p.geom_type != "Polygon"
            or not p.is_valid
            or abs(p.area - r["m2"]) > 0.01
            or abs(p.length - r["boundary_m"]) > 0.001
            or abs(lat - r["lat"]) > 1e-8
            or abs(lon - r["lon"]) > 1e-8
            or r["public_crossed"]
            or r["tribal_crossed"]
        ):
            raise ValueError("Assembly geometry")
        if (
            identity(r) in cards
            and p.symmetric_difference(swan.project(cards[identity(r)]["geometry"])).area > 0.01
        ):
            raise ValueError("Card outline")


def check_fields(files):
    keys = (
        set(
            """ac_per_day also_in area assemblies basis binding binding_gate bitterroot_missing_fit boundary_m cached_only calibration capacity cat contexts coordinates counts days_without_refill decisions deck discretion distinct_pass_sites drop excluded fail feasible floor floor_m floor_stations floor_verdict free_after free_before gate gates geometry gross_models high id ids inholding intermediate km lat left lift links lon low m m2 margin missing models n near new_ids parcel parcels pass passed passes pilot_capacity_days pilot_storm_days prior public_adjacent public_crossed public_shared_m published r2 reason repeated return_15_25_m right road road_m round_trip_m_per_km routed rows score scratch_bytes screened se_m seed seeds shortfall sites ski_ac ski_ac_above_floor ski_share snowrecon_id station steep steep_max_run_m steep_sustained threshold tier tiers tiles totals tracked transport tribal_crossed type unverified usfs_adjacent usfs_shared_count usfs_shared_m value vert_above_floor_m vert_above_snowline_m vertical view_rays windows winter_status wy_pin zone""".split()
        )
        | set(DECKS)
        | set(us.CFG["models"])
    )
    labels = keys | {
        "unknown",
        "D_star",
        "Polygon",
        "MultiLineString",
        "west-us",
        "return",
        "missing fit",
        "missing, multipart or ambiguous key",
        "no new contiguous unit",
        "private or county check",
        "disconnected seed",
        "source changed",
        "uncached",
        "Salt River south",
        PIN,
    }

    def visit(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k not in keys and not re.fullmatch(r"(?=[A-Z0-9.-]*[0-9])[A-Z0-9.-]+", k):
                    raise ValueError("Unexpected field")
                visit(v)
        elif isinstance(x, list):
            for v in x:
                visit(v)
        elif (
            isinstance(x, str)
            and x not in labels
            and not re.fullmatch(
                r"(?=[A-Z0-9.-]*[0-9])[A-Z0-9.-]+(?: \+ [A-Z0-9.-]+)*|[a-f0-9]{64}|n\d\dw\d{3}|[A-Z][a-z]+, (MT|ID|WY)|(?:cell-|Adams)\d+|avon|crouch|dworshak-north|elk-river|madison-(north|lake|west|south)|montana",
                x,
            )
        ):
            raise ValueError("Unexpected assembly text")

    visit(files)


def validate(folder=OUT, metrics=None):
    names = ["index", "seeds", "assemblies", "report", "plan"]
    if {p.name for p in folder.iterdir()} - {"sites.json", "winter_access.json"} != {*(n + ".json" for n in names), "README.md"}:
        raise ValueError("Assembly files")
    live, seeds_data, audit, report, plan = [read(folder / (n + ".json")) for n in names]
    live = payload(PRODUCT, live)
    check_fields([live, seeds_data, audit, report, plan])
    seeds_by_id = {s["id"]: s for s in seeds_data["rows"] if not s["excluded"]}
    rows = audit["rows"]
    by_id = {identity(r): r for r in rows}
    if (
        len(by_id) != len(rows)
        or len({members(r) for r in rows}) != len(rows)
        or report["totals"] != tally(rows)
        or report["sites"] != sites(rows)
        or report["sites"] != sites(live["rows"])
        or set(report["windows"]) != set(seeds_by_id)
        or report["published"] != len(live["rows"])
        or report["scratch_bytes"] > 2 * 2**30
        or plan["cached_only"] != (plan["free_before"] < 5 * 2**30)
    ):
        raise ValueError("Assembly totals")
    for r in rows:
        g = r["gates"]
        ac = g["floor"]["ski_ac"]
        v = r["vert_above_snowline_m"]
        inputs = dict(
            road_m=r["road_m"],
            steep_sustained=g["steep"]["value"],
            transport=g["transport"]["value"],
            return_15_25_m=r["return_15_25_m"],
            ski_ac_above_floor=ac,
            vert_above_floor_m=v,
            models=us.capacity(ac, v),
        )
        if r["drop"] < us.CFG["minimum_vertical_m"]:
            inputs["drop"] = r["drop"]
        result = us.evaluate(inputs)
        if (
            any(result[k] != r[k] for k in ("tier", "gates", "binding_gate"))
            or r["passed"] != (r["tier"] == "pass")
            or r["floor_m"] is None
            or r["floor_m"] != seeds_by_id[r["seed"]]["floor_m"]
            or r["inholding"] != (r["public_shared_m"] >= 0.75 * r["boundary_m"])
        ):
            raise ValueError("Assembly decision")
    for r in live["rows"]:
        if metrics:
            metrics(r)
        check = dict(r, calibration=r["calibration"].copy())
        us.apply(check)
        record = by_id[identity(r)]
        if (
            check != r
            or record["gates"] != r["calibration"]["gates"]
            or any(r[k] != record[k] for k in r.keys() & record.keys() - {"gates"})
        ):
            raise ValueError("Assembly card")
    check_geometry(folder)


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        seeds()
        fetch()
        graph()
        run()
        publish()
        validate()
        shutil.rmtree(WORK)
    elif sys.argv[1:] == ["check"]:
        validate()
    else:
        raise SystemExit("Specify build or check")
