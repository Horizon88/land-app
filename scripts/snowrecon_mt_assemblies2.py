"""R0 Montana assembly expansion. Run with build or check. No changes to source decks."""

from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack, nullcontext
from functools import lru_cache
from unittest.mock import patch
import shutil
import sys

import numpy as np
import shapely as sh

import snowrecon_mtidwy_assemblies as asm
import snowrecon_clearwater_mt as sweep
import snowrecon_nv_sweep as staging
from snowrecon_clearwater_mt import belt, c, mt, swan, us
from snowrecon_mtidwy_assemblies import digest, read, members, identity, recovery

OUT = asm.OUT.parent / "mt-assemblies-2"
WORK = mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/mt-assemblies-2/index.json"
FIELDS = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
GIB = 2**30


def guard():
    free = shutil.disk_usage(WORK).free
    if free < 5 * GIB:
        raise RuntimeError("Below 5 GiB")
    staging.budget()
    return free, staging.PEAK_BYTES


@contextmanager
def staged_tile(key):
    # Reserve space for an entire 1/3 arcsecond tile before writing to scratch.
    free, used = guard()
    if recovery.tile(key).startswith("/vsicurl/") and min(free - 5 * GIB, 2 * GIB - used) < GIB // 2:
        raise RuntimeError(f"Insufficient staging room for {key}")
    with staging.staged_tile(key) as result:
        guard()
        yield result


def frontage(p, tree):
    return float(
        sh.union_all(
            [p.boundary.intersection(tree.geometries[i]) for i in tree.query(p, predicate="intersects")]
        ).length
    )


@contextmanager
def terrain(area):
    """Reproduce the #211 merge grid, keeping any missing source only in RAM after staging."""
    with ExitStack() as stack:
        paths = []
        for key in mt.tiles(area.bounds):
            guard()
            with staged_tile(key) as (path, source):
                guard()
                if source == "cache":
                    paths.append(str(path))
                else:
                    mem = stack.enter_context(sweep.rasterio.MemoryFile(path.read_bytes()))
                    paths.append(mem.name)
        merge = sweep.merge
        with patch.object(mt, "fetch", lambda pair: None), patch.object(
            sweep, "merge", lambda files, **kw: merge(paths, **kw)
        ), sweep.terrain(area) as (ds, _):
            yield ds


def replay():
    before = guard()[0]
    if sweep.FIELDS != FIELDS:
        raise ValueError("Unexpected schema")
    batches = []

    # Retain #211's original state/county, privacy, exclusion and grouping logic.
    def collect(ds, lots, names, shapes, tree, public, forest, name, stats, state):
        batches.append((ds, lots, names, tree, public, forest))
        return []

    with patch.object(sweep, "terrain", lambda area: nullcontext((area, []))), patch.object(
        c, "route", collect
    ), patch.object(mt, "save", lambda *args: None):
        sweep.screen()
    rows = []
    for area, lots, names, tree, public, forest in batches:
        guard()
        path = WORK / ("cell-" + digest([area.bounds, sorted(lots), us.CFG]) + ".json")
        if not path.exists():
            print("replay", area.bounds, len(lots), flush=True)
            batch = []
            with terrain(area) as ds:
                for group in mt.assemblies(lots):
                    if len(group) > 3:
                        continue
                    p = sh.union_all([lots[k] for k in group])
                    if p.geom_type != "Polygon" or not p.is_valid:
                        continue
                    road = p.distance(tree.geometries[tree.nearest(p)])
                    if road > us.CFG["road_limit_m"]:
                        continue
                    w = c.geometry_window(ds, [p])
                    tile = ds.read(1, window=w)
                    samples = tile[c.geometry_mask([p], tile.shape, ds.window_transform(w), invert=True)]
                    if not samples.size or not np.isfinite(samples).all():
                        continue
                    drop = float(samples.max()) - float(samples.min())
                    county = ", ".join(sorted({names[k] for k in group}))
                    if drop < us.screening_relief_m():
                        row = dict(
                            pool="b",
                            parcel="+".join(group),
                            drop=drop,
                            touches=bool(len(forest.query(p, predicate="touches"))),
                        )
                        if len(group) == 1 and row["touches"]:
                            row.update(
                                belt.measure(ds, p, group, "montana", county, road, public, forest, drop)
                            )
                    else:
                        row = belt.measure(ds, p, group, "montana", county, road, public, forest, drop)
                        row["pool"] = "a"
                    if "tier" in row:
                        row.update(geometry=asm.outline(p), snowrecon_id="CW-MT-" + "-".join(group))
                    batch.append(row)
            mt.save(path, batch)
        rows.extend(read(path))
    counts = Counter(r["pool"] for r in rows)
    reference = read(sweep.WORK / "screen.json")
    stats = reference["stats"]
    routed = {members(r): r for r in rows if r["pool"] == "a"}
    for original in reference["rows"]:
        match = routed[members(original)]
        if any(match[k] != original[k] for k in ("tier", "drop", "score", "return_15_25_m", "calibration")):
            raise ValueError("Clearwater Montana replay drift")
    if counts != dict(a=stats["routed"], b=stats["relief_reject"]):
        raise ValueError(counts)
    mt.save(WORK / "replay.json", dict(rows=rows, free_before=before, peak=guard()[1]))
    print(counts, guard(), flush=True)


configured = asm.ids.configured


def page(r):
    return WORK / ("dnrc-" + digest([int(r["lat"] * 15), int(r["lon"] * 10)]) + ".json")


result_path = configured(asm.result_path, WORK=WORK)


def sources():
    for deck in (
        "swan-bigbelt",
        "bigbelt-seam",
        "garnet",
        "wave2",
        "clearwater",
        "swmt",
        "mtidwy-recovery",
    ):
        yield deck, asm.deck(deck)
    central = read(OUT.parent / "colorado/montana-index.json")
    yield "central", central["rows"] + central["rejected"]
    yield "west", read(asm.ROOT / "docs/snowrecon_inholdings.json")["rows"]
    yield "wave1", read(asm.OUT / "assemblies.json")["rows"]


def prior():
    seen, passes = {}, {}
    for _, rows in sources():
        for r in rows:
            if r.get("area", "").endswith(", MT"):
                seen[members(r)] = identity(r)
                if r["passed"]:
                    passes[members(r)] = identity(r)
    return seen, passes


def decisions():
    return {
        name: digest(
            [
                (identity(r), r.get("calibration", r)["tier"], r["passed"])
                for r in rows
                if r.get("area", "").endswith(", MT")
            ]
        )
        for name, rows in sources()
    }


def seeds():
    data = read(WORK / "replay.json")
    staging.PEAK_BYTES = max(staging.PEAK_BYTES, data["peak"])
    wave1 = read(asm.OUT / "seeds.json")
    old = {r["id"] for r in wave1["rows"] if not r["excluded"]}
    blocked = set(read(asm.OUT / "assemblies.json")["parcels"])
    seen, _ = prior()
    pool = list(data["rows"])
    for key, rows in sources():
        if key in ("clearwater", "swmt", "mtidwy-recovery", "wave1"):
            continue
        pool.extend(
            dict(r, pool="c", zone=r.get("zone", "montana")) for r in rows if r["area"].endswith(", MT")
        )
    counts = {key: Counter(selected=0) for key in "abc"}
    jobs = {}
    used = set()
    for r in pool:
        key = r["pool"]
        tally = counts[key]
        group = members(r)
        tally["screened"] += 1
        if key == "b" and len(group) != 1:
            reason = "assembly"
        elif key == "b" and not r["touches"]:
            reason = "no_contact"
        elif identity(r) in old or blocked.intersection(group):
            reason = "wave1"
        elif key != "c" and group in seen:
            reason = "published"
        elif group in used:
            reason = "repeat"
        else:
            v = asm.verdict(r)
            reason = asm.excluded(v)
            if key == "b" and v["floor_m"] is not None and v["binding_gate"] not in ("floor", "steep"):
                reason = None
            if not reason:
                jobs[identity(r)] = r
                used.add(group)
        tally[(reason or "selected").replace(" ", "_")] += 1
    summary = dict(
        counts=counts,
        decisions=decisions(),
        bitterroot_missing_fit=wave1["bitterroot_missing_fit"],
        bitterroot=len(asm.deck("bitterroot")),
        regeneration={k: digest([r for r in data["rows"] if r["pool"] == k]) for k in "ab"},
        rows=[dict(deck=r["pool"], excluded=None, **asm.verdict(r)) for r in jobs.values()],
    )
    mt.save(OUT / "seeds.json", summary)
    mt.save(WORK / "jobs.json", list(jobs.values()))
    mt.save(
        OUT / "plan.json",
        dict(
            free_before=data["free_before"],
            cached_only=False,
            rows=[
                dict(
                    id=id,
                    tiles=list(mt.tiles(sh.geometry.shape(r["geometry"]).bounds)),
                    missing=[
                        t
                        for t in mt.tiles(sh.geometry.shape(r["geometry"]).bounds)
                        if recovery.tile(t).startswith("/vsicurl/")
                    ],
                )
                for id, r in jobs.items()
            ],
        ),
    )
    print(counts, guard(), flush=True)


def targets():
    return [(r["pool"], r) for r in read(WORK / "jobs.json")]


@lru_cache(32)
def batch_inventory(path):
    return configured(asm.inventory, page=lambda r: path)({"area": "Montana, MT"})


def inventory(r):
    polys, attrs = batch_inventory(page(r))
    region = swan.project(r["geometry"]).buffer(2000).envelope
    valid = {
        k for k, a in attrs.items() if str(a["COUNTYCD"]).zfill(2) == k[:2] and region.intersects(polys[k])
    }
    return {k: polys[k] for k in polys if k in valid}, attrs


def fetch():
    from concurrent.futures import ThreadPoolExecutor

    if sweep.FIELDS != FIELDS:
        raise ValueError("DNRC fields")
    batches = defaultdict(list)
    for _, r in targets():
        batches[page(r)].append(r)

    def request(item):
        path, rows = item
        box = sh.box(*sh.total_bounds([sh.geometry.shape(r["geometry"]) for r in rows]))
        acquire = configured(asm.acquire, page=lambda r: path, disk=guard, OUT=OUT)
        acquire(("MT", dict(rows[0], geometry=box.__geo_interface__)))

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(request, batches.items()))


def graph():
    public, forest, tribes = recovery.context("MT")
    seen, passes = prior()
    used, work = set(), {}
    for number, (key, r) in enumerate(targets()):
        if number % 25 == 0:
            print("seed", number, len(used), flush=True)
        guard()
        polys, attrs = inventory(r)
        seed = members(r)
        run = work[identity(r)] = dict(deck=key, groups=[], also_in=[], repeated=0, reason=None)
        if not set(seed) <= polys.keys():
            run["reason"] = "missing, multipart or ambiguous key"
            continue
        base = sh.union_all([polys[k] for k in seed])
        if base.symmetric_difference(swan.project(r["geometry"])).area / base.area > 0.001:
            run["reason"] = "source changed"
            continue
        county = recovery.counties("mt")[r["area"].rsplit(", ", 1)[0]][1]

        @lru_cache(None)
        def eligible(k):
            p = polys[k]
            return not recovery.exclusion(p, attrs[k], "MT") and county.covers(
                sh.Point(*mt.inverse(p.centroid.x, p.centroid.y))
            )

        if not all(map(eligible, seed)):
            run["reason"] = "private or county check"
            continue
        for group in asm.grow(
            seed,
            polys,
            eligible,
            lambda k: frontage(polys[k], forest),
            lambda k: bool(len(forest.query(polys[k], predicate="dwithin", distance=50))),
        ):
            refs = asm.existing(group, seen, passes)
            if refs:
                run["also_in"].append(dict(parcels=group, ids=refs))
                continue
            if group in used:
                run["repeated"] += 1
                continue
            p = sh.union_all([polys[k] for k in group])
            if p.geom_type != "Polygon" or not p.is_valid:
                continue
            length = frontage(p, public)
            used.add(group)
            run["groups"].append(
                dict(
                    parcels=group,
                    links=asm.connections(group, polys),
                    m2=p.area,
                    public_shared_m=length,
                    usfs_shared_m=frontage(p, forest),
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
    mt.save(WORK / "graph.json", work)
    print(Counter(r["reason"] for r in work.values()), len(used), flush=True)


def run():
    with ExitStack() as stack:

        @lru_cache(None)
        def tile(key):
            guard()
            with staged_tile(key) as (path, source):
                guard()
                if source == "cache":
                    return str(path)
                return stack.enter_context(sweep.rasterio.MemoryFile(path.read_bytes())).name

        aligned = contextmanager(configured(asm.terrain.__wrapped__, tile=tile))
        configured(
            asm.run,
            WORK=WORK,
            OUT=OUT,
            targets=targets,
            disk=guard,
            inventory=inventory,
            result_path=result_path,
            terrain=aligned,
        )()


def publish():
    configured(
        asm.publish,
        WORK=WORK,
        OUT=OUT,
        PRODUCT=PRODUCT,
        targets=targets,
        disk=guard,
        inventory=inventory,
        result_path=result_path,
    )()


    label_sites()


def site_history(rows):
    """Match whole connected components, including indirect parcel overlap."""
    prior_passes = [(set(members(r)), identity(r)) for r in read(asm.OUT / "assemblies.json")["rows"]
                    if r["passed"] and r["area"].endswith(", MT")]
    extensions = {}
    sites = asm.sites(rows)
    existing = 0
    for site in sites:
        keys = set(site)
        matches = sorted(pid for group, pid in prior_passes if group & keys)
        if not matches:
            continue
        existing += 1
        for row in rows:
            if row["passed"] and keys.intersection(members(row)):
                extensions[identity(row)] = matches
    return dict(new_pass_sites=len(sites) - existing, extension_sites=existing, extensions=extensions)


def label_sites():
    report = read(OUT / "report.json")
    index = read(OUT / "index.json")
    index.pop("_inputs")
    history = site_history(index["rows"])
    report.update(history)
    index.update(history)
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "index.json", asm.stamped(PRODUCT, index))



def validate(folder=OUT, metrics=None):
    extra = "new_pass_sites extension_sites extensions a b c assembly no_contact missing_fit wave1 repeat selected central west regeneration bitterroot".split()
    check_fields = configured(
        asm.check_fields, DECKS=asm.DECKS + extra + ["swmt", "mtidwy-recovery", "Deer Lodge, MT"]
    )
    configured(asm.validate, PRODUCT=PRODUCT, check_fields=check_fields)(folder, metrics)
    history = site_history(read(folder / "assemblies.json")["rows"])
    for name in ("report.json", "index.json"):
        data = read(folder / name)
        if any(data.get(k) != v for k, v in history.items()):
            raise ValueError("Prior site classification")
    if read(folder / "seeds.json")["decisions"] != decisions():
        raise ValueError("Prior decisions changed")


def build():
    seeds()
    fetch()
    graph()
    run()
    publish()
    validate()


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    staging.WORK = WORK
    if sys.argv[1:] == ["build"]:
        if any(WORK.iterdir()):
            raise SystemExit(f"Clean wave 2 scratch before replay: {WORK}")
        replay()
        build()
        shutil.rmtree(WORK)
    elif sys.argv[1:] == ["check"]:
        validate()
    else:
        raise SystemExit("Expected build or check")
