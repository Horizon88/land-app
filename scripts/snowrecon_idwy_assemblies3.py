"""Return-directed Idaho and Wyoming assemblies. R0 fits and gates stay fixed."""

import sys
from collections import Counter, defaultdict
from functools import lru_cache
import numpy as np
from scipy.ndimage import map_coordinates
from snowrecon_public_contact import public_contact as contact, DISTANCES as TOLS, TOLERANCE
import shapely as sh
from shapely.ops import transform
from snowrecon_terrain import segment_return
import snowrecon_idwy_assemblies2 as wave
from snowrecon_idwy_assemblies2 import first, us, mt, rec, c, swan, ids, read, digest, members

OUT = first.OUT.parent / "idwy-assemblies-3"
WORK = mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/idwy-assemblies-3/index.json"
CAP = 8
SOURCES = {"240": first.OUT, "246": wave.OUT}
COUNTIES = "Valley Clearwater Shoshone Benewah Kootenai Bonner Boundary Latah Idaho Adams Teton Lincoln Sublette Park".split()
disk = ids.configured(wave.disk, WORK=WORK)
page = ids.configured(first.page, WORK=WORK)
inventory = ids.configured(first.inventory, page=page, service=wave.service)
acquire = ids.configured(first.acquire, page=page, service=wave.service, disk=disk, OUT=OUT)
result_path = ids.configured(first.result_path, WORK=WORK)


def only_return(r):
    return r["binding_gate"] == "intermediate" and {
        k for k, g in r["gates"].items() if g["pass"] is not True
    } == {"intermediate"}


def fit(p, area):
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    f = us.floor(lat, lon)
    if f["floor_m"] is None:
        return None
    station = next(
        s["id"]
        for s in sorted(f["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2]))
        if us.storm(s["id"])["snwd"]["interval"]
    )
    return dict(
        lat=lat,
        lon=lon,
        area=area,
        station=us.storm(station)["ghcn_id"],
        pilot_storm_days=us.storm(station)["snwd"]["interval"],
        floor_m=f["floor_m"],
    )


def old_jobs():
    original = {first.identity(r): r for _, r in first.targets()}
    second = {r["id"]: r for r in read(wave.OUT / "seeds.json")["rows"] if not r["excluded"]}
    for src, folder in SOURCES.items():
        a = read(folder / "assemblies.json")
        by_seed = defaultdict(list)
        for r in a["rows"]:
            if r["area"][-2:] in ("ID", "WY") and only_return(r):
                by_seed[r["seed"]].append(r)
        for seed, rows in by_seed.items():

            def union(group):
                return sh.union_all([swan.project(a["parcels"][k]) for k in group])

            group = sorted({k for r in rows for k in r["parcels"]})
            if src == "240":
                prev = original[seed]
                job = {
                    k: prev[k]
                    for k in ("lat", "lon", "area", "station", "pilot_storm_days", "floor_m", "zone")
                }
            else:
                job = fit(union(second[seed]["parcels"]), rows[0]["area"])
                if not job:
                    raise ValueError("Missing R0 fit")
                job["zone"] = "cell-" + second[seed]["deck"].split("-")[-1]
            if not job or any(x["floor_m"] != job["floor_m"] for x in rows):
                raise ValueError(seed)
            job.update(
                snowrecon_id=seed,
                geometry=first.outline(union(group).envelope),
                starts=[
                    dict(
                        id=first.identity(x),
                        parcels=x["parcels"],
                        tier=x["tier"],
                        value=x["return_15_25_m"],
                    )
                    for x in rows
                ],
            )
            yield src, job


def fetch(jobs):
    with first.ThreadPoolExecutor(3) as pool:
        list(pool.map(acquire, jobs))


def prepare():
    ids.configured(wave.prep, WORK=WORK, disk=disk)()


def pool_b():
    # Reuse the published rejection ledger. Reconstruct only its masked
    # polygons, without reclassifying a route or changing its gate result.
    prior = {k for folder in SOURCES.values() for k in read(folder / "assemblies.json")["parcels"]}
    jobs = []
    rows = []
    seen = set()
    counts = defaultdict(lambda: Counter(dict.fromkeys(map(str, TOLS), 0)))
    for state in ("ID", "WY"):
        forest = rec.context(state)[1]
        for r in read(wave.OUT / "seeds.json")["rows"]:
            if r["pool"] != "b" or r["area"][-2:] != state:
                continue
            disk()
            (k,) = r["parcels"]
            data = read(WORK / (r["deck"] + ".json"))
            p = sh.from_wkb(bytes.fromhex(data["polys"][k]))
            if data["names"][k] != r["area"][:-4]:
                raise ValueError("County drift")
            metric = {str(t): contact(p, forest, t) for t in TOLS}
            reason = None
            if (state, k) in seen:
                reason = "duplicate"
            else:
                seen.add((state, k))
                tally = counts[r["area"]]
                tally["screened"] += 1
                for t, m in metric.items():
                    tally[t] += int(m > 0)
                if k in prior:
                    reason = "previous member"
                elif not metric[str(TOLERANCE)]:
                    reason = "no contact"
                elif state == "ID" and r["area"][:-4] in wave.available():
                    reason = "unavailable"
                else:
                    job = fit(p, r["area"])
                    if not job:
                        reason = "missing fit"
                    else:
                        job.update(
                            snowrecon_id=r["id"],
                            geometry=wave.outline(p),
                            zone="cell-" + r["deck"].split("-")[-1],
                            starts=[dict(id=r["id"], parcels=[k], tier="rejected", value=None)],
                        )
                        jobs.append(("contact", job))
            rows.append(
                dict(
                    id=r["id"],
                    area=r["area"],
                    parcel=k,
                    source=r["deck"],
                    gate=r["binding_gate"],
                    shared_m=metric,
                    excluded=reason,
                )
            )
        rec.context.cache_clear()
        del forest
    mt.save(WORK / "contact.json", dict(rows=rows, counts=counts, jobs=jobs))
    print(counts, len(jobs), flush=True)
    return jobs


def network(r):
    county, state = r["area"].split(", ")
    county_shape = rec.counties(state.lower())[county][1]
    polys, attrs = inventory(r)

    @lru_cache(None)
    def eligible(k):
        a = attrs[k]
        p = polys[k]
        return (
            a.get("County", county) == county
            and (state != "WY" or (a["jurisdicti"] or "").upper() == county.upper())
            and not rec.exclusion(p, a, state)
            and county_shape.covers(sh.Point(*mt.inverse(p.centroid.x, p.centroid.y)))
        )

    keys = list(polys)
    tree = sh.STRtree(list(polys.values()))
    edges = defaultdict(list)
    reached = set()
    todo = []
    skipped = {}
    for s in r["starts"]:
        group = s["parcels"]
        if not set(group) <= polys.keys():
            skipped[s["id"]] = "missing parcel"
        elif not all(eligible(k) for k in group):
            skipped[s["id"]] = "public tribal or county"
        elif not first.connected(group, first.connections(group, polys)):
            skipped[s["id"]] = "disconnected"
        else:
            todo.extend(group)
    for k in todo:
        if k in reached:
            continue
        reached.add(k)
        for i in tree.query(polys[k], predicate="touches"):
            other = keys[i]
            if first.shared(polys[k], polys[other]) >= first.EDGE and eligible(other):
                edges[k].append(other)
                todo.append(other)
    return dict(edges=edges, skipped=skipped, parts=sorted(reached))


def networks(jobs):
    for state in ("ID", "WY"):
        for _, r in jobs:
            if not r["area"].endswith(state):
                continue
            disk()
            graph = network(r)
            mt.save(WORK / ("net-" + first.identity(r) + ".json"), graph)
            print(first.identity(r), len(graph["parts"]), graph["skipped"], flush=True)
        rec.context.cache_clear()


def best_line(ds, p):
    w = c.geometry_window(ds, [p], pad_x=2, pad_y=2)
    grid = ds.window_transform(w)
    z = ds.read(1, window=w)
    inside = c.geometry_mask([p], z.shape, grid, invert=True)
    evidence = {}
    segment_return(z, inside, grid.a, local=p, dst=grid, evidence=evidence)
    if "path" not in evidence:
        return None
    return np.array([grid * (x + 0.5, y + 0.5) for y, x in evidence["path"]])


def crossings(ds, a, b):
    """Directed steepest 30 m chords entering b from a across their shared edge."""
    edge = a.boundary.intersection(b.boundary)
    if edge.length < first.EDGE:
        return []
    w = c.geometry_window(ds, [edge.envelope], pad_x=7, pad_y=7)
    grid = ds.window_transform(w)
    z = ds.read(1, window=w)
    mask = c.geometry_mask([edge.buffer(31)], z.shape, grid, invert=True)
    y, x = np.where(mask)
    starts = np.column_stack((grid.c + (x + 0.5) * grid.a, grid.f + (y + 0.5) * grid.e))
    ii = sh.contains_xy(a, *starts.T)
    y, x, starts = y[ii], x[ii], starts[ii]
    if not len(x):
        return []
    angles = np.arange(16) * np.pi / 8
    dirs = np.stack((np.sin(angles), np.cos(angles)), axis=1)
    coords = np.stack((y, x), axis=1)[:, None, :] + dirs * (30 / grid.a)
    vals = map_coordinates(z, coords.transpose(2, 0, 1), order=1, output=float, cval=np.inf)
    pick = vals.argmin(axis=1)
    pitch = np.degrees(np.arctan((z[y, x] - vals.min(axis=1)) / 30))
    ends = starts + dirs[pick, ::-1] * [30, -30]
    valid = (pitch >= 15) & (pitch <= 25) & sh.contains_xy(b, *ends.T)
    chords = np.stack((starts[valid], ends[valid]), axis=1)
    if not len(chords):
        return []
    return chords[sh.covers(a.union(b), sh.linestrings(chords))]


def extensions(ds, polys, net, starts, roads):
    @lru_cache(None)
    def chords(a, b):
        return crossings(ds, polys[a], polys[b])

    @lru_cache(None)
    def line(group):
        return best_line(ds, sh.union_all([polys[k] for k in group]))

    for start in starts:
        if start["id"] in net["skipped"]:
            continue
        for direction in ("down", "up"):
            group = tuple(sorted(start["parcels"]))
            path = []
            while len(group) < CAP:
                best = line(group)
                candidates = []
                for k in group:
                    for other in sorted(set(net["edges"].get(k, [])) - set(group)):
                        rays = chords(k, other) if direction == "down" else chords(other, k)
                        if not len(rays):
                            continue
                        rays = np.asarray(rays)
                        if direction == "up":
                            rays = rays[:, ::-1]
                        if best is not None:
                            end, prev = best[[-1, -2]] if direction == "down" else best[[0, 1]]
                            # Prefer a direct continuation. Otherwise follow the closest
                            # intermediate corridor that crosses into the neighbour.
                            cost = np.linalg.norm(rays[:, 0] - end, axis=1) + np.linalg.norm(
                                rays[:, 1] - rays[:, 0] - (end - prev), axis=1
                            )
                        else:
                            cost = sh.distance(sh.points(rays[:, 0]), polys[k].centroid)
                        nearest = int(np.argmin(cost))
                        dist = polys[other].distance(roads.geometries[roads.nearest(polys[other])])
                        candidates.append(
                            (
                                float(cost[nearest]),
                                dist if direction == "down" else 0,
                                other,
                                k,
                                rays[nearest],
                            )
                        )
                if not candidates:
                    break
                for _, _, other, k, ray in sorted(candidates, key=lambda x: x[:4]):
                    nxt = tuple(sorted(group + (other,)))
                    p = sh.union_all([polys[j] for j in nxt])
                    if p.geom_type == "Polygon" and p.is_valid:
                        break
                else:
                    break
                path = path + [
                    dict(left=k, right=other, direction=direction, chord=[mt.inverse(*xy) for xy in ray])
                ]
                group = nxt
                yield start["id"], group, path, p


def priority(item):
    src, r = item
    county = r["area"][:-4]
    return (COUNTIES.index(county) if county in COUNTIES else len(COUNTIES), src, first.identity(r))


def project_area(polys, net):
    return transform(mt.inverse, sh.box(*sh.total_bounds([polys[k] for k in net["parts"]]))).envelope


def roads_for(area, state):
    return c.roads(
        area, [code for code, g in rec.counties(state.lower()).values() if g.intersects(area.buffer(0.025))]
    )


def grow(jobs, cached_only=False):
    for src, r in sorted(jobs, key=priority):
        disk()
        key = first.identity(r)
        dest = WORK / ("paths-" + key + ".json")
        if dest.exists():
            continue
        net = read(WORK / ("net-" + key + ".json"))
        data = dict(paths=[], tiles=[], missing=[], pending=False, skipped=net["skipped"])
        if net["parts"]:
            polys, _ = inventory(r)
            area = project_area(polys, net)
            data["tiles"] = list(mt.tiles(area.bounds))
            data["missing"] = [t for t in data["tiles"] if rec.tile(t).startswith("/vsicurl/")]
            data["pending"] = bool(data["missing"] and cached_only)
            if not data["pending"]:
                roads = roads_for(area, r["area"][-2:])
                print("start", key, area.bounds, flush=True)
                with first.terrain(area) as ds:
                    for origin, group, path, p in extensions(ds, polys, net, r["starts"], roads):
                        data["paths"].append(dict(origin=origin, parcels=group, path=path))
        mt.save(dest, data)
        print("paths", key, len(data["paths"]), flush=True)


def targets():
    return sorted(read(WORK / "old.json"), key=priority) + sorted(
        read(WORK / "contact.json")["jobs"], key=priority
    )


def previous():
    seen, passes = wave.prior()
    for r in read(OUT.parent / "wy-sweep/index.json")["rows"]:
        seen[members(r)] = first.identity(r)
        if r["passed"]:
            passes[members(r)] = first.identity(r)
    for folder in SOURCES.values():
        for row in read(folder / "assemblies.json")["rows"]:
            if row["area"][-2:] not in ("ID", "WY"):
                continue
            seen[members(row)] = first.identity(row)
            if row["passed"]:
                passes[members(row)] = first.identity(row)
    return seen, passes


def graph(jobs):
    seen, passes = previous()
    used = {}
    runs = {}
    for src, r in jobs:
        disk()
        key = first.identity(r)
        data = read(WORK / ("paths-" + key + ".json"))
        batch = runs[key] = dict(deck=src, groups=[], also_in=[], repeated=0, reason=None)
        polys, _ = inventory(r)
        for item in data["paths"]:
            group = tuple(item["parcels"])
            refs = first.existing(group, seen, passes)
            if refs:
                batch["also_in"].append(dict(parcels=group, ids=refs, origin=item["origin"]))
                continue
            if group in used:
                batch["repeated"] += 1
                if item["origin"] not in used[group]["origins"]:
                    used[group]["origins"].append(item["origin"])
                continue
            p = sh.union_all([polys[k] for k in group])
            links = first.connections(group, polys)
            if not first.connected(group, links) or len(group) > CAP:
                raise ValueError("Connection")
            record = dict(
                parcels=group,
                links=links,
                m2=p.area,
                boundary_m=p.length,
                public_crossed=False,
                tribal_crossed=False,
                growth="return",
                mode="contact" if src == "contact" else "directed",
                origins=[item["origin"]],
                extension=item["path"],
            )
            used[group] = record
            batch["groups"].append(record)
        if not batch["groups"]:
            batch["reason"] = "uncached" if data["pending"] else "no new corridor"
    return runs


def annotate(jobs, runs):
    for state in ("ID", "WY"):
        public, forest, tribes = rec.context(state)
        for src, r in jobs:
            key = first.identity(r)
            if r["area"][-2:] != state or not runs[key]["groups"]:
                continue
            polys, _ = inventory(r)
            for g in runs[key]["groups"]:
                p = sh.union_all([polys[k] for k in g["parcels"]])
                if rec.exclusion(p, {}, state):
                    raise ValueError("Public overlap")
                length = contact(p, public)
                front = {str(t): contact(p, forest, t) for t in TOLS}
                g.update(
                    public_shared_m=length,
                    usfs_shared_m=front[str(TOLERANCE)],
                    sensitivity=front,
                    inholding=length >= 0.75 * p.length,
                    public_adjacent=bool(len(public.query(p, predicate="dwithin", distance=50))),
                    usfs_adjacent=bool(len(forest.query(p, predicate="dwithin", distance=50))),
                )
            print("annotated", key, len(runs[key]["groups"]), flush=True)
        rec.context.cache_clear()
        del public, forest, tribes
    mt.save(WORK / "graph.json", runs)


def contact_growth(jobs, cached_only=False):
    # Nearby seed envelopes reuse one aligned terrain grid. Avoid downloading
    # the same TIFF ranges for every neighbouring cadastral fragment.
    batches = []
    for _, r in sorted(jobs, key=priority):
        disk()
        key = first.identity(r)
        dest = WORK / ("paths-" + key + ".json")
        if dest.exists():
            continue
        net = read(WORK / ("net-" + key + ".json"))
        data = dict(paths=[], tiles=[], missing=[], pending=False, skipped=net["skipped"])
        if not net["parts"] or not any(net["edges"].values()):
            mt.save(dest, data)
            continue
        polys, _ = inventory(r)
        area = project_area(polys, net)
        data["tiles"] = list(mt.tiles(area.bounds))
        data["missing"] = [t for t in data["tiles"] if rec.tile(t).startswith("/vsicurl/")]
        if cached_only and data["missing"]:
            data["pending"] = True
            mt.save(dest, data)
            continue
        for batch in batches:
            combined = batch[0].union(area).envelope
            x, y, X, Y = combined.bounds
            if (
                max(X - x, Y - y) < 0.22
                and r["area"] == batch[1]
                and set(mt.tiles(combined.bounds)) == set(data["tiles"])
            ):
                batch[0] = combined
                break
        else:
            batch = [area, r["area"], []]
            batches.append(batch)
        batch[2].append((r, net, data, dest, area))

    def process(batch):
        area, county, items = batch
        print("batch", county, len(items), area.bounds, flush=True)
        with first.terrain(area) as ds:
            for r, net, data, dest, local in items:
                disk()
                roads = roads_for(local, county[-2:])
                polys, _ = inventory(r)
                for origin, group, path, p in extensions(ds, polys, net, r["starts"], roads):
                    data["paths"].append(dict(origin=origin, parcels=group, path=path))
                mt.save(dest, data)
                print("paths", first.identity(r), len(data["paths"]), flush=True)

    with first.ThreadPoolExecutor(3) as pool:
        list(pool.map(process, batches))


def plan(jobs, cached_only=False):
    entries = []
    for _, r in jobs:
        key = first.identity(r)
        info = read(WORK / ("paths-" + key + ".json"))
        entries.append(dict(id=key, **{k: info[k] for k in ("tiles", "missing", "pending", "skipped")}))
    mt.save(
        OUT / "plan.json",
        dict(rows=entries, cached_only=cached_only, free_before=read(WORK / "before.json")["free"]),
    )


def route(ds, p, group, r, tree):
    row = first.route(ds, p, group, r, tree)
    row["snowrecon_id"] = row["snowrecon_id"].replace("ASM-", "ID3-")
    return row


def configured(fn, **kw):
    return ids.configured(
        fn,
        WORK=WORK,
        OUT=OUT,
        PRODUCT=PRODUCT,
        result_path=result_path,
        disk=disk,
        route=route,
        inventory=inventory,
        outline=wave.outline,
        **kw
    )


def run(jobs):
    def one(j):
        configured(first.run, targets=lambda: [j])()

    with first.ThreadPoolExecutor(3) as pool:
        list(pool.map(one, jobs))


def earlier():
    for src, folder in SOURCES.items():
        for r in read(folder / "assemblies.json")["rows"]:
            if r["area"][-2:] in ("ID", "WY"):
                yield src, r


def snapshots():
    result = defaultdict(list)
    for src, r in earlier():
        result[src].append([first.identity(r), r["tier"], r["passed"]])
    for deck in first.DECKS:
        if deck in ("wy-sweep", "bitterroot"):
            continue
        for r in first.deck(deck):
            if r.get("area", "")[-2:] in ("ID", "WY"):
                result[deck].append([first.identity(r), r.get("calibration", r)["tier"], r["passed"]])
    for deck, r in wave.pool_c():
        result[deck + "-legacy"].append(
            [r.get("snowrecon_id", r.get("id")), r.get("calibration", r)["tier"], r.get("passed")]
        )
    for deck in ("wy-sweep", "mtidwy-recovery"):
        data = read(OUT.parent / deck / "index.json")
        result[deck] = [
            [r.get("snowrecon_id", r.get("id")), r.get("calibration", r).get("tier"), r.get("passed")]
            for r in data["rows"]
            if r.get("area", "")[-2:] in ("ID", "WY")
        ]
    return {k: digest(v) for k, v in result.items()}


def seeds():
    b = read(WORK / "contact.json")
    selected = Counter()
    exclusions = Counter()
    for src, r in earlier():
        if only_return(r):
            selected[src] += 1
        else:
            exclusions["multiple misses" if r["binding_gate"] == "intermediate" else "other gate"] += 1
    rows = []
    for src, r in targets():
        key = first.identity(r)
        batch = read(WORK / ("paths-" + key + ".json"))
        rows.append(
            dict(id=key, deck=src, area=r["area"], floor_m=r["floor_m"], starts=r["starts"], excluded=None)
        )
        exclusions.update(batch["skipped"].values())
    mt.save(
        OUT / "seeds.json",
        dict(
            rows=rows,
            counts=selected,
            exclusions=exclusions,
            contact_counts=b["counts"],
            rejected=b["rows"],
            contact_exclusions=Counter(x["excluded"] for x in b["rows"] if x["excluded"]),
            decisions=snapshots(),
        ),
    )


def details(rows):
    history = list(earlier())
    choices = defaultdict(list)
    for r in rows:
        for k in r["origins"]:
            choices[k].append(r["tier"])
    outcomes = {}
    for src, r in history:
        if not only_return(r):
            continue
        options = choices[first.identity(r)]
        outcomes[first.identity(r)] = (
            "pass"
            if "pass" in options
            else "discretion" if "discretion" in options else "fail" if options else "no new extension"
        )
    sub = [
        outcomes[first.identity(r)]
        for src, r in history
        if r["area"] == "Sublette, WY" and r["tier"] == "discretion" and only_return(r)
    ]
    prior = {k for _, r in history if r["passed"] for k in r["parcels"]}
    sites = first.sites(rows)
    return dict(
        by_mode={
            mode: first.tally([r for r in rows if r["mode"] == mode]) for mode in ("contact", "directed")
        },
        outcomes=outcomes,
        conversions=Counter(outcomes.values()),
        sublette=Counter(sub),
        sublette_pass="pass" in sub,
        new_pass_sites=sum(not prior.intersection(s) for s in sites),
        extends={
            first.identity(r): [
                first.identity(v)
                for _, v in history
                if v["passed"] and set(v["parcels"]).intersection(r["parcels"])
            ]
            for r in rows
            if r["passed"]
        },
        sensitivity={str(t): sum(r["sensitivity"][str(t)] > 0 for r in rows) for t in TOLS},
        tol_m=TOLERANCE,
        nevada="Closed under R0 with zero passes in #233 and #241",
    )


def publish():
    seeds()
    configured(first.publish, targets=targets)()
    data = read(OUT / "report.json")
    rows = read(OUT / "assemblies.json")["rows"]
    data.update(details(rows))
    data["distinct_prior"] = len({tuple(x["parcels"]) for v in data["also_in"].values() for x in v})
    mt.save(OUT / "report.json", data)
    p = OUT / "index.json"
    label_variants(p, data)


def label_variants(p, data):
    live = read(p)
    for row in live["rows"]:
        row["extends"] = data["extends"].get(first.identity(row), [])
    mt.save(p, first.stamped(PRODUCT, live))


def check_geometry(folder=OUT):
    ids.configured(first.check_geometry, MAX_PARTS=CAP)(folder)
    audit = read(folder / "assemblies.json")
    parts = {k: swan.project(p) for k, p in audit["parcels"].items()}
    for r in audit["rows"]:
        group = set(r["parcels"])
        if not r["extension"] or r["growth"] != "return":
            raise ValueError("Missing path")
        for step in reversed(r["extension"]):
            left, right = step["left"], step["right"]
            group.remove(right)
            a, b = parts[left], parts[right]
            line = sh.LineString([mt.project(*xy) for xy in step["chord"]])
            if (
                left not in group
                or first.shared(a, b) < 20
                or abs(line.length - 30) > 0.001
                or not a.covers(sh.Point(line.coords[0]))
                or not b.covers(sh.Point(line.coords[-1]))
                or not a.union(b).covers(line)
                or step["direction"] not in ("up", "down")
            ):
                raise ValueError("Invalid extension")


def check_fields(files):
    names = set(
        """by_mode chord contact contact_counts contact_exclusions conversions directed direction distinct_prior down duplicate exclusions extends extension growth mode mtidwy-recovery nevada new_pass_sites origin origins outcomes pending rejected relief sensitivity shared_m skipped source starts sublette sublette_pass tol_m up""".split()
    )
    names.update(
        {
            "Closed under R0 with zero passes in #233 and #241",
            "missing fit",
            "multiple misses",
            "no contact",
            "no new corridor",
            "no new extension",
            "other gate",
            "previous member",
            "missing parcel",
            "public tribal or county",
            "disconnected",
        }
    )
    names.update(snapshots())
    source = read(wave.OUT / "seeds.json")["rows"]
    names.update(r["area"] for r in source if r["pool"] == "b")
    names.update(r["deck"] for r in source if r["pool"] == "b")
    ids.configured(first.check_fields, DECKS=names | set(first.DECKS))(files)


def validate(metrics=None):
    def load(path):
        v = read(path)
        if path.name == "plan.json":
            if v["free_before"] < 5 * wave.GIB or type(v["cached_only"]) != bool:
                raise ValueError("Disk guard")
            if any(x["pending"] != bool(v["cached_only"] and x["missing"]) for x in v["rows"]):
                raise ValueError("Coverage")
            # First-wave validation assumes fallback is used only below the guard.
            # Here cached-only is explicit, and must still meet the guard.
            v = dict(v, cached_only=False)
        return v

    ids.configured(
        first.validate, PRODUCT=PRODUCT, check_geometry=check_geometry, check_fields=check_fields, read=load
    )(OUT, metrics)
    data = read(OUT / "seeds.json")
    report = read(OUT / "report.json")
    rows = read(OUT / "assemblies.json")["rows"]
    if data["decisions"] != snapshots() or any(report[k] != v for k, v in details(rows).items()):
        raise ValueError("Outcome drift")
    for card in read(OUT / "index.json")["rows"]:
        if card["extends"] != report["extends"].get(first.identity(card), []):
            raise ValueError("Prior site drift")
    previous_groups = {members(r) for _, r in earlier()}
    passed = [set(members(r)) for _, r in earlier() if r["passed"]]
    for r in rows:
        if members(r) in previous_groups or any(s <= set(r["parcels"]) for s in passed):
            raise ValueError("Prior group")
        if r["area"][-2:] not in ("ID", "WY") or r["usfs_shared_m"] != r["sensitivity"][str(TOLERANCE)]:
            raise ValueError("Contact")
    counts = defaultdict(lambda: Counter(dict.fromkeys(map(str, TOLS), 0)))
    for r in data["rejected"]:
        if r["excluded"] == "duplicate":
            continue
        tally = counts[r["area"]]
        tally["screened"] += 1
        for t, m in r["shared_m"].items():
            tally[t] += int(m > 0)
    if counts != data["contact_counts"]:
        raise ValueError("Sensitivity")


def build(cached_only=False):
    if WORK.exists() and any(WORK.iterdir()):
        raise ValueError("Use a clean ID/WY wave-three scratch directory")
    prepare()
    mt.save(WORK / "old.json", list(old_jobs()))
    pool_b()
    jobs = targets()
    fetch(jobs)
    networks(jobs)
    grow([j for j in jobs if j[0] != "contact"], cached_only)
    contact_growth([j for j in jobs if j[0] == "contact"], cached_only)
    plan(jobs, cached_only)
    annotate(jobs, graph(jobs))
    run(jobs)
    publish()


if __name__ == "__main__":
    if sys.argv[1:] in (["build"], ["build", "--cached-only"]):
        build("--cached-only" in sys.argv)
    elif sys.argv[1:] != ["check"]:
        raise SystemExit("Expected build or check")
    validate()
