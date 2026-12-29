"""Montana wave 3. R0 routes extending private fall lines in both directions."""

from collections import Counter, OrderedDict
from contextlib import contextmanager, ExitStack
from functools import lru_cache
import sys
import shutil
import io
from unittest.mock import patch

import numpy as np
from PIL import Image
import requests

import shapely as sh
from shapely.ops import transform

import snowrecon_mt_assemblies2 as w
from snowrecon_terrain import segment_return
from snowrecon_mt_assemblies2 import asm, c, mt, us, swan, recovery, read, members, identity, digest, sweep
from snowrecon_public_contact import public_contact, DISTANCES, TOLERANCE

OUT = w.OUT.parent / "mt-assemblies-3"
WORK = mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/mt-assemblies-3/index.json"


def setup():
    WORK.mkdir(parents=True, exist_ok=True)
    w.WORK = w.staging.WORK = WORK
    return w.guard()[0]


def replay():
    print("Free before", setup(), flush=True)
    with patch.object(w, "terrain", native_terrain):
        w.replay()
    data = read(WORK / "replay.json")
    rejects = [r for r in data["rows"] if r["pool"] == "b"]
    if digest(rejects) != read(w.OUT / "seeds.json")["regeneration"]["b"]:
        raise ValueError("Wave 2 relief replay drift")
    mt.save(WORK / "rejects.json", rejects)
    print("Recovered", len(rejects), flush=True)


def audit(path):
    return read(path / "assemblies.json")


def prior():
    seen, passes = w.prior()
    for row in audit(w.OUT)["rows"]:
        seen[members(row)] = identity(row)
        if row["passed"]:
            passes[members(row)] = identity(row)
    return seen, passes


def return_bound(r):
    return (
        r["area"].endswith(", MT")
        and r["tier"] in ("fail", "near")
        and r["binding_gate"] == "intermediate"
        and r["floor_m"] is not None
        and all(g["pass"] for k, g in r["gates"].items() if k != "intermediate")
    )


def priority(r):
    order = {"Madison, MT": 0, "Park, MT": 1, "Powell, MT": 2}
    return (order.get(r["area"], 3), -r.get("return_15_25_m", 0), identity(r))


def lots_in_mask():
    shapes = {}
    for path in sorted(sweep.WORK.glob("dnrc-*.json")):
        for f in asm.checked(read(path)["features"], w.FIELDS):
            pid = f["properties"]["PARCELID"]
            if f["geometry"] and pid:
                shapes[pid] = f["geometry"]
    return shapes


def contacts():
    setup()
    _, forest, _ = recovery.context("MT")
    shapes = lots_in_mask()
    old = set(audit(asm.OUT)["parcels"]) | set(audit(w.OUT)["parcels"])
    counts = Counter()
    table = {str(t): dict(groups=0, singles=0) for t in DISTANCES}
    rejects = read(WORK / "rejects.json")
    seeds = []
    lengths = {}
    for row in rejects:
        group = members(row)
        for pid in group:
            if pid not in lengths:
                p = swan.project(shapes[pid])
                lengths[pid] = [public_contact(p, forest, t) for t in DISTANCES]
        # A multi-parcel reject is a diagnostic only. Only its exterior can count.
        if len(group) == 1:
            values = lengths[group[0]]
        else:
            values = [0] * len(DISTANCES)
            if any(lengths[k][-1] for k in group):
                p = sh.union_all([swan.project(shapes[k]) for k in group])
                values = [public_contact(p, forest, t) for t in DISTANCES]
        for t, value in zip(DISTANCES, values):
            if value > 0:
                table[str(t)]["groups"] += 1
                table[str(t)]["singles"] += int(len(group) == 1)
        if len(group) > 1:
            counts["multipart"] += 1
        elif not values[DISTANCES.index(TOLERANCE)]:
            counts["no_contact"] += 1
        elif old.intersection(group):
            counts["prior"] += 1
        else:
            pid = group[0]
            g = sh.geometry.shape(shapes[pid])
            county = recovery.county_of("mt", g)
            lon, lat = mt.inverse(*swan.project(g).centroid.coords[0])
            fit = us.floor(lat, lon)
            if not county or fit["floor_m"] is None:
                counts["missing_fit"] += 1
                continue
            st = next(
                (
                    s
                    for s in sorted(
                        fit["stations"],
                        key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2]),
                    )
                    if us.storm(s["id"])["snwd"]["interval"]
                ),
                None,
            )
            if not st:
                counts["missing_station"] += 1
                continue
            seeds.append(
                dict(
                    parcel=pid,
                    area=county + ", MT",
                    lat=lat,
                    lon=lon,
                    geometry=shapes[pid],
                    station=st["ghcn_id"],
                    pilot_storm_days=us.storm(st["id"])["snwd"]["interval"],
                    snowrecon_id="CW-MT-" + pid,
                    zone="montana",
                    floor_m=fit["floor_m"],
                    source="contact",
                )
            )
    mt.save(
        WORK / "contacts.json", dict(rows=seeds, sensitivity=table, excluded=counts, screened=len(rejects))
    )
    print(table, counts, len(seeds), flush=True)


def station(lat, lon):
    fit = us.floor(lat, lon)
    st = next(
        s
        for s in sorted(
            fit["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2])
        )
        if us.storm(s["id"])["snwd"]["interval"]
    )
    return dict(
        lat=lat, lon=lon, station=st["ghcn_id"], pilot_storm_days=us.storm(st["id"])["snwd"]["interval"]
    )


def return_jobs():
    jobs = []
    shapes = lots_in_mask()
    anchors = {identity(r): r for _, rows in w.sources() for r in rows if "snowrecon_id" in r}
    for path, key in [(asm.OUT, "wave1"), (w.OUT, "wave2")]:
        data = audit(path)
        for r in data["rows"]:
            if not return_bound(r):
                continue
            if r["seed"] not in anchors:
                ids = r["seed"].split("-")[2:]
                center = sh.union_all([swan.project(shapes[k]) for k in ids]).centroid
                lon, lat = mt.inverse(center.x, center.y)
                anchors[r["seed"]] = station(lat, lon)
            base = anchors[r["seed"]]
            if us.floor(base["lat"], base["lon"])["floor_m"] != r["floor_m"]:
                raise ValueError("R0 anchor drift")
            p = sh.union_all([swan.project(data["parcels"][k]) for k in members(r)])
            jobs.append(
                dict(
                    r,
                    source=key,
                    geometry=asm.outline(p),
                    zone="montana",
                    station=base["station"],
                    pilot_storm_days=base["pilot_storm_days"],
                    anchor=[base["lat"], base["lon"]],
                )
            )
    return sorted(jobs, key=priority)


def fetch(mode):
    setup()
    jobs = return_jobs() if mode == "return" else sorted(read(WORK / "contacts.json")["rows"], key=priority)
    print(mode, len(jobs), flush=True)
    folder = WORK / mode
    folder.mkdir(exist_ok=True)
    w.WORK = folder
    mt.save(folder / "jobs.json", [dict(r, pool=mode) for r in jobs])
    w.fetch()


def seeds():
    setup()
    pool = read(WORK / "contacts.json")
    pool.pop("rows")
    jobs = [r for mode in ("return", "contact") for r in read(WORK / mode / "jobs.json")]
    stats = Counter(r["source"] for r in jobs)
    print(stats, flush=True)
    mt.save(
        OUT / "seeds.json",
        dict(
            pool_b=pool,
            counts=stats,
            rows=[
                dict(id=identity(r), source=r["source"], parcels=members(r), floor_m=r["floor_m"])
                for r in jobs
            ],
        ),
    )


CAP = 8


def best_line(ds, p):
    window = c.geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(window)
    z = ds.read(1, window=window, masked=True).filled(np.nan)
    mask = c.geometry_mask([p], z.shape, dst, invert=True)
    evidence = {}
    value = segment_return(z, mask, dst.a, local=p, dst=dst, evidence=evidence)
    if not value:
        return 0, None
    xy = (evidence["path"][:, ::-1] + 0.5) * [dst.a, dst.e] + [dst.c, dst.f]
    return value, sh.LineString(xy)


def neighbors(group, polys, eligible):
    if len(group) >= CAP:
        return
    base = sh.union_all([polys[k] for k in group])
    for k in sorted(polys.keys() - set(group)):
        p = polys[k]
        if not base.touches(p) or not any(asm.shared(p, polys[j]) >= asm.EDGE for j in group):
            continue
        if eligible(k):
            yield k


def growth(seed, polys, eligible, measure, road):
    """Follow the longest measured crossing. Permit extensions at either end."""
    if not all(k in polys and eligible(k) for k in seed) or not asm.connected(
        seed, asm.connections(seed, polys)
    ):
        return
    group = seed
    value, _ = measure(group)
    path = []
    while len(group) < CAP:
        options = []
        base = sh.union_all([polys[k] for k in group])
        for k in neighbors(group, polys, eligible):
            unit = tuple(sorted((*group, k)))
            drop, line = measure(unit)
            if drop <= value or line is None:
                continue
            # A better line entirely on a neighbour is not an extension.
            inside = line.intersection(base)
            added = line.intersection(polys[k])
            if not inside.length or not added.length:
                continue
            down = polys[k].contains(sh.Point(line.coords[-1]))
            up = polys[k].contains(sh.Point(line.coords[0]))
            if not down and not up:
                continue
            direction = "down" if down else "up"
            options.append((-drop, road(sh.Point(line.coords[-1])), k, unit, direction, line))
        if not options:
            return
        neg, _, k, group, direction, line = min(options)
        path.append(
            dict(
                added=k,
                direction=direction,
                before_m=value,
                after_m=-neg,
                trace=transform(mt.inverse, line).__geo_interface__,
            )
        )
        value = -neg
        yield group, list(path)


def contact_metrics(p, public, forest):
    table = {
        str(t): dict(
            public_shared_m=public_contact(p, public, t), usfs_shared_m=public_contact(p, forest, t)
        )
        for t in DISTANCES
    }
    active = table[str(TOLERANCE)]
    return dict(
        **active,
        sensitivity=table,
        public_adjacent=active["public_shared_m"] > 0,
        usfs_adjacent=active["usfs_shared_m"] > 0,
        inholding=active["public_shared_m"] >= 0.75 * p.length,
    )


def route_job(r, polys, attrs, public, forest, area, ds):
    seed = members(r)
    county = r["area"].split(", ")[0]
    region = recovery.counties("mt")[county][1]
    sh.prepare(region)

    @lru_cache(None)
    def eligible(k):
        p = polys[k]
        return not recovery.exclusion(p, attrs[k], "MT") and region.covers(
            sh.Point(*mt.inverse(p.centroid.x, p.centroid.y))
        )

    if not all(k in polys and eligible(k) for k in seed):
        return dict(reason="private_or_county", rows=[])
    base = sh.union_all([polys[k] for k in seed])
    if base.symmetric_difference(swan.project(r["geometry"])).area / base.area > 0.001:
        return dict(reason="changed", rows=[])
    codes = [code for code, g in recovery.counties("mt").values() if g.intersects(area.buffer(0.025))]
    roads = c.roads(area, codes)

    def road(p):
        return p.distance(roads.geometries[roads.nearest(p)])

    def polygon(group):
        return sh.union_all([polys[k] for k in group])

    @lru_cache(None)
    def measure(group):
        p = polygon(group)
        if not p.is_valid or p.geom_type != "Polygon":
            return 0, None
        return best_line(ds, p)

    rows = []
    anchor = dict(r)
    if "anchor" in r:
        anchor["lat"], anchor["lon"] = r["anchor"]
    for group, path in growth(seed, polys, eligible, measure, road):
        p = polygon(group)
        facts = contact_metrics(p, public, forest)
        row = asm.route(ds, p, dict(parcels=group, **facts), anchor, roads)
        if abs(row["return_15_25_m"] - path[-1]["after_m"]) > 1e-6:
            raise ValueError("Return changed during evaluation")
        row.update(
            growth="return",
            extension=path,
            mode=r["pool"],
            source=r["source"],
            boundary_m=p.length,
            links=asm.connections(group, polys),
            sensitivity=facts["sensitivity"],
            geometry=asm.outline(p),
        )
        rows.append(row)
    return dict(rows=rows, reason=None if rows else "no_extension")


def run(mode, cached_only=False):
    setup()
    w.WORK = WORK / mode
    public, forest, _ = recovery.context("MT")
    for i, (_, r) in enumerate(w.targets()):
        w.guard()
        output = w.WORK / (identity(r) + ".json")
        if output.exists():
            continue
        polys, attrs = w.inventory(r)
        area = transform(mt.inverse, sh.box(*sh.total_bounds(list(polys.values())))).envelope
        missing = [k for k in mt.tiles(area.bounds) if recovery.tile(k).startswith("/vsicurl/")]
        print(i, r["area"], identity(r), len(polys), missing, flush=True)
        if cached_only and missing:
            continue
        with native_paths(area) as paths:
            terrain = contextmanager(w.configured(asm.terrain.__wrapped__, tile=paths.__getitem__))
            with terrain(area) as ds:
                result = route_job(r, polys, attrs, public, forest, area, ds)
        mt.save(output, dict(result, tiles=list(mt.tiles(area.bounds)), peak=w.guard()[1]))


# Keep a bounded, process-local cache of native compressed blocks shared by
# neighbouring windows. Nothing is written to the common DEM cache.
_blocks = OrderedDict()


def crop_tile(key, area):
    """Read the original TNM GeoTIFF header and only blocks intersecting this merge window."""
    cache = mt.CACHE / "dem" / f"USGS_13_{key}.tif"
    if cache.exists():
        return str(cache)
    url = f"{w.staging.TNM}/{key}/{cache.name}"
    with requests.Session() as session:

        def get(first, last):
            block_id = (key, first, last)
            if block_id in _blocks:
                _blocks.move_to_end(block_id)
                return _blocks[block_id]
            for attempt in range(4):
                try:
                    with session.get(
                        url, headers={"Range": f"bytes={first}-{last}"}, timeout=60, stream=True
                    ) as res:
                        res.raise_for_status()
                        if res.status_code != 206 or not res.headers["Content-Range"].startswith(
                            f"bytes {first}-{last}/"
                        ):
                            raise ValueError("Unexpected TNM byte range")
                        block = res.content
                        if len(block) != last - first + 1:
                            raise ValueError("Incomplete TNM block")
                        _blocks[block_id] = block
                        while sum(map(len, _blocks.values())) > 128 * 1024 * 1024:
                            _blocks.popitem(last=False)
                        return block
                except (requests.RequestException, ValueError):
                    if attempt == 3:
                        raise

        head = get(0, 65535)
        with Image.open(io.BytesIO(head)) as im:
            tw, th = im.tag_v2[322], im.tag_v2[323]
            starts, sizes = im.tag_v2[324], im.tag_v2[325]
            cols = (im.width + tw - 1) // tw
            x0, y0 = im.tag_v2[33922][3:5]
            dx, dy = im.tag_v2[33550][:2]
        bounds = area.buffer(0.0225).envelope
        selected = []
        for i, (offset, size) in enumerate(zip(starts, sizes)):
            j, k = divmod(i, cols)
            x, y = x0 + k * tw * dx, y0 - j * th * dy
            if bounds.intersects(sh.box(x, y - th * dy, x + tw * dx, y)):
                if selected and selected[-1][1] + 1 == offset:
                    selected[-1][1] += size
                else:
                    selected.append([offset, offset + size - 1])
        return head, [(a, get(a, b)) for a, b in selected]


@contextmanager
def native_paths(area):
    with ExitStack() as stack:
        paths = {}
        for key in mt.tiles(area.bounds):
            w.guard()
            tile = crop_tile(key, area)
            if isinstance(tile, str):
                paths[key] = tile
            else:
                head, blocks = tile
                mem = stack.enter_context(sweep.rasterio.MemoryFile())
                mem.write(head)
                for offset, block in blocks:
                    mem.seek(offset)
                    mem.write(block)
                paths[key] = mem.name
        yield paths


@contextmanager
def native_terrain(area):
    with native_paths(area) as paths:
        merge = sweep.merge
        with patch.object(mt, "fetch", lambda pair: None), patch.object(
            sweep, "merge", lambda files, **kw: merge(list(paths.values()), **kw)
        ), sweep.terrain(area) as (ds, _):
            yield ds


def example():
    setup()
    _, forest, _ = recovery.context("MT")
    data = audit(asm.OUT)
    for r in data["rows"]:
        if not (r["area"].endswith(", MT") and r["passed"] and r["usfs_adjacent"]):
            continue
        p = sh.union_all([swan.project(data["parcels"][k]) for k in members(r)])
        if public_contact(p, forest) > 0:
            clip = p.envelope.buffer(25)
            fee = sh.union_all(
                [
                    forest.geometries[i].intersection(clip)
                    for i in forest.query(clip, predicate="intersects")
                ]
            )
            result = dict(
                id=identity(r),
                fee=asm.outline(fee),
                sensitivity={str(t): public_contact(p, forest, t) for t in DISTANCES},
            )
            mt.save(OUT / "example.json", result)
            print(result["id"], result["sensitivity"], flush=True)
            return
    raise ValueError("No real Montana example")


def history(rows, passes):
    links = {}
    sites = asm.sites(rows)
    old = 0
    for site in sites:
        ids = sorted(pid for group, pid in passes.items() if set(group).intersection(site))
        if ids:
            old += 1
            for r in rows:
                if r["passed"] and set(members(r)).intersection(site):
                    links[identity(r)] = ids
    return dict(extensions=links, extension_sites=old, new_pass_sites=len(sites) - old)


def decisions():
    return dict(
        w.decisions(), wave2=digest([(identity(r), r["tier"], r["passed"]) for r in audit(w.OUT)["rows"]])
    )


def publish(cached_only=False):
    setup()
    seen, passes = prior()
    prior_links = {}
    deferred = []
    rows = {}
    parts = {}
    outcomes = {}
    reasons = Counter()
    contexts = {}
    replayed = read(WORK / "replay.json")
    peak = replayed["peak"]
    for mode in ("return", "contact"):
        w.WORK = WORK / mode
        for _, seed in w.targets():
            sid = identity(seed)
            path = w.WORK / (sid + ".json")
            if not path.exists():
                if not cached_only:
                    raise ValueError("Incomplete run " + sid)
                deferred.append(sid)
                continue
            data = read(path)
            peak = max(data["peak"], peak)
            if data["reason"]:
                reasons[data["reason"]] += 1
            results = []
            for row in data["rows"]:
                group = members(row)
                refs = asm.existing(group, seen, passes)
                if refs:
                    prior_links.setdefault(sid, []).append(dict(parcels=group, ids=refs))
                    continue
                rid = identity(row)
                if rid in rows:
                    if group != members(rows[rid]):
                        raise ValueError("ID collision")
                    results.append(rid)
                    continue
                polys, _ = w.inventory(seed)
                for k in group:
                    parts.setdefault(k, asm.outline(polys[k]))
                rows[rid] = row
                results.append(rid)
            outcomes[sid] = results
            if results:
                polys, _ = w.inventory(seed)
                cover = sh.union_all([swan.project(rows[k]["geometry"]) for k in results])
                contexts[sid] = swan.neighbors(list(polys.items()), [], cover.envelope)
    ordered = sorted(rows.values(), key=lambda r: (swan.TIERS.index(r["tier"]), -r["score"], identity(r)))
    recovered = Counter({"pass": 0, "discretion": 0, "still_fail": 0})
    for sid, results in outcomes.items():
        if sid.startswith("ASM-"):
            tiers = {rows[k]["tier"] for k in results}
            recovered[
                "pass" if "pass" in tiers else "discretion" if "discretion" in tiers else "still_fail"
            ] += 1
    stats = asm.tally(ordered)
    by_mode = {mode: asm.tally([r for r in ordered if r["mode"] == mode]) for mode in ("return", "contact")}
    sensitivity = {
        str(t): dict(
            shared_m=sum(r["sensitivity"][str(t)]["usfs_shared_m"] for r in ordered),
            contacts=sum(r["sensitivity"][str(t)]["usfs_shared_m"] > 0 for r in ordered),
        )
        for t in DISTANCES
    }
    site_stats = history(ordered, passes)
    missing = [r for r in asm.deck("bitterroot") if asm.verdict(r)["floor_m"] is None]
    free, used = w.guard()
    report = dict(
        **stats,
        by_mode=by_mode,
        former_intermediate=recovered,
        **site_stats,
        sites=asm.sites(ordered),
        sensitivity=sensitivity,
        decisions=decisions(),
        outcomes=outcomes,
        excluded=reasons,
        prior=sum(map(len, prior_links.values())),
        also_in=prior_links,
        new_ids=len(ordered),
        bitterroot=dict(
            pr=235,
            missing_fit=len(missing),
            parcels=len({k for r in missing for k in members(r)}),
            screened=0,
        ),
        nevada=dict(pr=241, passes=0, screened=0),
        free_before=replayed["free_before"],
        free_after=free,
        scratch_bytes=max(used, peak),
    )
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "plan.json", dict(cached_only=cached_only, deferred=deferred))
    mt.save(OUT / "assemblies.json", dict(parcels=parts))
    mt.save(
        OUT / "index.json",
        asm.stamped(
            PRODUCT,
            dict(
                rows=ordered,
                contexts=contexts,
                **site_stats,
                passes=stats["passes"],
                distinct_pass_sites=stats["distinct_pass_sites"],
                screened=len(ordered),
            ),
        ),
    )
    print(stats, recovered, site_stats["new_pass_sites"], flush=True)


def check_geometry(folder=OUT):
    parts = {k: swan.project(g) for k, g in read(folder / "assemblies.json")["parcels"].items()}
    live = read(folder / "index.json")
    seeds = {s["id"]: s for s in read(folder / "seeds.json")["rows"]}
    recovery.check_geometry([dict(r, neighbors=live["contexts"][r["seed"]]) for r in live["rows"]])
    for r in live["rows"]:
        ids = list(seeds[r["seed"]]["parcels"])
        previous = None
        for step in r["extension"]:
            k = step["added"]
            if k in ids or not any(asm.shared(parts[k], parts[j]) >= asm.EDGE for j in ids):
                raise ValueError("Detached addition")
            base = sh.union_all([parts[j] for j in ids])
            line = transform(mt.project, sh.geometry.shape(step["trace"]))
            if (
                not base.touches(parts[k])
                or not line.intersection(base).length
                or not line.intersection(parts[k]).length
                or not sh.union_all([base, parts[k]]).buffer(0.001).covers(line)
                or step["after_m"] <= step["before_m"]
                or previous is not None
                and previous != step["before_m"]
            ):
                raise ValueError("Invalid crossing")
            previous = step["after_m"]
            ids.append(k)
        group = members(r)
        p = sh.union_all([parts[k] for k in group])
        if (
            not 2 <= len(group) <= CAP
            or tuple(sorted(ids)) != group
            or previous != r["return_15_25_m"]
            or not asm.connected(group, asm.connections(group, parts))
            or p.symmetric_difference(swan.project(r["geometry"])).area > 0.01
        ):
            raise ValueError("Assembly reconstruction")


def validate(folder=OUT, metrics=None):
    live = asm.payload(PRODUCT, read(folder / "index.json"))
    report = read(folder / "report.json")
    seeds = read(folder / "seeds.json")
    plan = read(folder / "plan.json")
    extra = """wave1 wave2 contact return mode source by_mode former_intermediate still_fail growth extension
             added direction up down before_m after_m trace sensitivity pool_b no_contact multipart
             missing_fit missing_station groups singles public_or_county private_or_county changed no_extension
             LineString MultiPolygon fee shared_m contacts pr bitterroot nevada outcomes deferred
             new_pass_sites extension_sites extensions""".split()
    fields = w.configured(
        asm.check_fields,
        DECKS=asm.DECKS + extra + ["swmt", "mtidwy-recovery", "central", "west", "Deer Lodge, MT"],
    )
    fields([live, report, seeds, plan, read(folder / "assemblies.json"), read(folder / "example.json")])
    rows = live["rows"]
    seen, passes = prior()
    expected = history(rows, passes)
    if (
        any(
            asm.tally([r for r in rows if r["mode"] == mode]) != report["by_mode"][mode]
            for mode in ("return", "contact")
        )
        or report["new_ids"] != len(rows)
        or sum(report["former_intermediate"].values())
        != sum(k.startswith("ASM-") for k in report["outcomes"])
        or len({members(r) for r in rows}) != len(rows)
        or report["decisions"] != decisions()
        or any(report[k] != v for k, v in asm.tally(rows).items())
        or any(live[k] != v or report[k] != v for k, v in expected.items())
        or set(report["outcomes"]) | set(plan["deferred"]) != {r["id"] for r in seeds["rows"]}
        or report["scratch_bytes"] > 2 * w.GIB
        or min(report["free_before"], report["free_after"]) < 5 * w.GIB
    ):
        raise ValueError("Coverage or prior decision drift")
    floors = {s["id"]: s["floor_m"] for s in seeds["rows"]}
    for row in rows:
        if metrics:
            metrics(row)
        check = dict(row, calibration=row["calibration"].copy())
        us.apply(check)
        active = row["sensitivity"][str(TOLERANCE)]
        if (
            check != row
            or row["tier"] != row["calibration"]["tier"]
            or row["passed"] != (row["tier"] == "pass")
            or not row["area"].endswith(", MT")
            or row["floor_m"] is None
            or row["floor_m"] != floors[row["seed"]]
            or asm.existing(members(row), seen, passes)
            or row["growth"] != "return"
            or any(row[k] != v for k, v in active.items())
            or row["inholding"] != (row["public_shared_m"] >= 0.75 * row["boundary_m"])
        ):
            raise ValueError("Gate, duplicate or contact drift")
    check_geometry(folder)


def build():
    setup()
    if any(WORK.iterdir()):
        raise SystemExit("Use empty wave 3 scratch")
    replay()
    contacts()
    example()
    fetch("return")
    fetch("contact")
    seeds()
    run("return")
    run("contact")
    publish()
    validate()
    shutil.rmtree(WORK)


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif sys.argv[1:] == ["check"]:
        validate()
    else:
        raise SystemExit("Expected build or check")
