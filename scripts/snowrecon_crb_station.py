"""Run 138: test continuous-return station agreement without changing policy."""

import argparse
import collections, pickle, csv, itertools
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shapely as sh
import numpy as np
import os
from functools import lru_cache
from unittest.mock import patch

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr138")
from snowrecon_handoff_audit import match
import snowrecon_continuous_return as crb
import snowrecon_crb_belt as belt
from snowrecon_crb_belt import core, lidar, r, T

CONTROLS = (r.AKA, "HB-035", "MP-08")


def crb_station_votes(result):
    """A positive drop requires an in-band edge and CR-B's legal 10 m connector."""
    values = result["estimates"]
    if len(values) != 16:
        raise ValueError("expected all sixteen Japan grids")
    return sum(float(x) > 0 for x in values)


def control(i, g, d, roads):
    card = d["cards"][i]
    src = lidar.surface(g)
    assert src[2] == 1 and src[4] == card["digest"]
    paths = belt.lines(g, src)
    points = belt.connected_minima(g, src, paths)
    points.append(card["base"])  # recorded point is retained for comparison
    old = belt.component_votes(g, src, points)
    measure = belt.station_measurer(g, src)
    parts = belt.parcels(i, d)
    results = []
    for point in points:
        result = measure(point)
        results.append(
            dict(point=point, votes=crb_station_votes(result), result=result)
        )
    ski_m = min(l.get("area_m", l.get("ski_m")) for l in parts)
    trials, best = belt.best_station(g, results, parts, roads, ski_m <= 0)
    for a, v, x in zip(trials, old, results):
        a.update(old_votes=v, estimates=x["result"]["estimates"])
    recorded = trials[-1]
    assert recorded["estimates"] == card["estimates"]
    print(
        i,
        recorded["median"],
        recorded["p25"],
        "best",
        best["median"],
        best["p25"],
        flush=True,
    )
    assert best
    # Independent replay at the chosen point, including the final connector.
    assert crb.measure(g, best["point"], src)["estimates"] == best["estimates"]
    prior = r.read("crb_belt")["table"][i]
    selected = next(t for t in trials if t["point"] == best["point"])
    return dict(
        surface=src[4],
        trials=trials,
        recorded=recorded,
        best=best,
        old_votes=selected["old_votes"],
        prior_max=prior["max_votes"],
        travel=prior["travel"],
        rule10=prior["rule10"],
        ski_m=ski_m,
        lots=[l["ref"] for l in parts],
        geometry=card["geometry"],
    )


def controls(limit):
    belt.phase("controls")
    d = r.read("crb")
    gs = {i: belt.shape(d["cards"][i]["geometry"]) for i in CONTROLS}
    roads = belt.road_cache(gs)
    out = {}
    for i, g in gs.items():
        assert not belt.reserve(r.keys(g, 17), limit)
        x = control(i, g, d, roads)
        out[i] = x
        r.save(T / ("control-" + i), x)
    return out


def diagnostics(out):
    failures = []
    a, h, m = [out[i]["best"] for i in CONTROLS]
    if abs(a["median"] - 178.36) > 0.5 or abs(a["p25"] - 178.27) > 0.5:
        failures.append(r.AKA)
    recorded = out["HB-035"]["recorded"]
    if (recorded["median"], recorded["p25"]) != (
        120.2129897380309,
        119.68400738433604,
    ) or any(
        t["gate"] == "eligible"
        and crb.verdict("lidar_search", t["median"], t["p25"]) == "pass"
        for t in out["HB-035"]["trials"]
    ):
        failures.append("HB-035")
    if m["median"] >= 150:
        failures.append("MP-08")
    return failures


def priority(row):
    d = row["km"]
    return (
        next(
            (j for j, k in enumerate(("niseko", "rusutsu", "furano")) if d[k] <= 30), 3
        ),
        row["lots"],
        -row["upper_m"],
        row["key"],
    )


def jobs():
    prior = r.read("crb_belt")

    rows = sorted(
        [x for x in prior["sweep"]["rows"] if x["status"] == "station review"],
        key=priority,
    )
    cache = {}
    for n in sorted({x["source"] for x in rows}):
        d = belt.book(n)
        parts = d.get("parcels", d.get("shapes", d.get("lots", {})))
        wanted = {a["path"] for a in rows if a["source"] == n}
        for path, town, x in belt.source_rows(d, n):
            if path not in wanted:
                continue
            keys = x["lots"]
            if x.get("geometry") or isinstance(x.get("outline"), dict):
                g = belt.shape(x.get("geometry") or x["outline"])
            else:
                if not all(k in parts for k in keys):
                    parts = {**belt.restore_lots(), **parts}
                g = sh.union_all(
                    [belt.shape(parts[k].get("geometry", parts[k])) for k in keys]
                )
            cache[n, path] = (keys, g, x.get("low") if n == 323 else None)
    result = []
    seen = {}
    for a in rows:
        if a["key"] in seen:
            seen[a["key"]].setdefault("also", []).append(a)
            continue
        seen[a["key"]] = a
        keys, g, old_base = cache[a["source"], a["path"]]
        assert belt.fingerprint(g) == a["key"]
        q = prior["sweep"]["measurements"][a["key"]]
        result.append(
            dict(
                row=a,
                keys=keys,
                old_base=old_base,
                g=g,
                paths=q["paths"],
                digest=q["surface"],
            )
        )
    assert len(result) == 1249
    d = r.read("crb")
    gs = belt.geo(d)
    hb = r.read("hb035_tomamu")["lots"]
    for j, x in enumerate(prior["extensions"]):
        if x["reason"] != "no #142 station on addition":
            continue
        i = x["id"]
        parts = (
            hb
            if i == "HB-035"
            else d["cards"][i]["lots"] if i == "MP-01" else r.whole()["lots"]
        )
        added = sh.union_all([belt.shape(parts[k]["geometry"]) for k in x["indices"]])
        g = gs[i].union(added)
        result.append(dict(row=x, extension=j, g=g, added=added))
    assert len(result) == 1654
    return result


def efficient_worker(task):
    # Cache the world-anchored graph per footprint. connected_minima and
    # station_measurer both request it with the same dummy base.
    name, g, paths, digest, added = task
    path = T / name
    if path.exists():
        return
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ), patch.object(crb, "prepare", lru_cache(1)(crb.prepare)):
        src = lidar.surface(g)
        if digest and digest != src[4]:
            raise ValueError(("surface", name, digest, src[4]))
        if src[2] != 1:
            r.save(path, dict(missing=belt.analyse(g)["missing"], coverage=src[2]))
            return
        if paths is None:
            paths = belt.lines(g, src)
        points = belt.connected_minima(g, src, paths) if paths else []
        trials = []
        measure = None
        for point in points:
            if added is not None and not added.covers(sh.Point(point)):
                continue
            if measure is None:
                measure = belt.station_measurer(g, src)
            v = measure(point)
            if "estimates" not in v:
                trials.append(dict(point=point, reason=v["reason"]))
                continue
            trials.append(
                dict(
                    point=point,
                    votes=crb_station_votes(v),
                    median=v["median"],
                    p25=v["p25"],
                    estimates=v["estimates"],
                    reference=v["reference"],
                )
            )
        r.save(
            path,
            dict(trials=trials, surface=src[4], relief=src[3], endpoints=len(points)),
        )


def runjobs(items, limit):
    batch = {}
    for x in items:
        name = "trial-" + r.gid(x["g"])
        x["name"] = name
        if (T / name).exists():
            continue
        if name not in batch:
            batch[name] = (
                name,
                x["g"],
                x.get("paths"),
                x.get("digest"),
                x.get("added"),
            )
        else:
            old = batch[name]
            area = (
                old[-1].union(x["added"])
                if old[-1] is not None and "added" in x
                else None
            )
            batch[name] = (*old[:-1], area)
    keys = set().union(*(r.keys(g, 17) for _, g, *_ in batch.values()))
    print(
        "queued",
        len(batch),
        "missing",
        sum(not r.path(k).exists() for k in keys),
        flush=True,
    )
    missing = set(belt.reserve(keys, limit))
    for name, g, *_ in batch.values():
        if gap := missing & r.keys(g, 17):
            r.save(T / name, dict(missing=sorted(gap)))
    with ProcessPoolExecutor(5) as pool:
        for j, _ in enumerate(pool.map(efficient_worker, batch.values())):
            if j % 20 == 0:
                belt.guard()
                print("done", j, flush=True)


def town(x):
    a = x["row"]
    if "town" in a:
        return a["town"]
    i = a["id"]
    if i == "HB-035":
        return r.read("hb035_tomamu")["identity"]["town"]
    if i == "MP-01":
        return "伊達市"
    return belt.p1(i)[0]["town"]


def archives(items):
    pins = {Path(a["url"]).name[:5]: a for a in r.b.read(r.view.MOJ)}
    groups = collections.defaultdict(list)
    for x in items:
        if x["row"].get("source") == 354:
            continue
        code = x["row"]["path"].split("/")[1] if x["row"].get("source") == 336 else None
        groups[town(x), code].append(x["g"].envelope)
    targets = collections.defaultdict(list)
    for f in r.b.scan.boundaries():
        p = f["properties"]
        name = p["N03_004"]
        code = p["N03_007"]
        for g in groups.get((name, code), []) + groups.get((name, None), []):
            if code in pins and (
                name != "札幌市"
                or belt.shape(f["geometry"]).intersects(g.buffer(0.003))
            ):
                targets[code].append(g)
    for code, geoms in sorted(targets.items(), key=lambda item: -len(item[1])):
        path = T / ("archive-" + code)
        if path.exists():
            continue
        belt.guard()
        pin = pins[code]
        f = r.v.CACHE / Path(pin["url"]).name
        if not f.exists() or r.view.digest(f) != pin["sha256"]:
            print("missing archive", code, flush=True)
            continue
        area = sh.union_all(list(set(geoms))).buffer(0.003)
        sh.prepare(area)
        parts = {
            r.p.c.digest(g): (g, ref, pin["sha256"])
            for g, ref in r.b.whole_lots(r.v.fringe.stream(f))
            if area.intersects(g)
        }
        path.write_bytes(pickle.dumps(parts))
        print(code, len(parts), flush=True)


def layers():
    path = T / "layers"
    if (
        "SNOWRECON_LANDUSE_CACHE" not in os.environ
        and not Path("/tmp/sr41/W09-05.zip").exists()
    ):
        # The shared local copy is checked by batch.layers against the same pinned digest.
        folder = T / "land"
        folder.mkdir(exist_ok=True)
        for f in [
            *Path("/tmp/sr41").glob("A*-15_01.zip"),
            Path("/tmp/lots451/land/W09-05.zip"),
        ]:
            if not (folder / f.name).is_symlink() and f.exists():
                (folder / f.name).symlink_to(f)
        os.environ["SNOWRECON_LANDUSE_CACHE"] = str(folder)
    if not path.exists():
        with patch.object(
            r.v,
            "TOWNS",
            [
                "札幌市",
                "岩見沢市",
                "美瑛町",
                "古平町",
                "寿都町",
                "伊達市",
                "仁木町",
                "留寿都村",
                "小樽市",
                "赤井川村",
                "占冠村",
                "壮瞥町",
                "倶知安町",
                "蘭越町",
                "真狩村",
                "豊浦町",
            ],
        ):
            env = r.v.layers()
            path.write_bytes(pickle.dumps((env, env[-1].rdcl)))
    env, meta = pickle.loads(path.read_bytes())
    env[-1].rdcl = meta
    if not (T / "osm").exists():
        (T / "osm").write_bytes(pickle.dumps(r.p.osm()))
    return env, pickle.loads((T / "osm").read_bytes())[0]


def road_index(roads):
    @lru_cache(None)
    def access(point):
        distance, xy = r.b.access(point, roads)
        if xy is None:
            # The shared index only queries within 0.025 degrees.
            p = sh.Point(point)
            crs = core.local_crs(p)
            root = core.to_metres(p, crs)
            hits = roads.query(p.buffer(0.15))
            if not len(hits):
                return None, None
            local = core.to_metres(roads.geometries.take(hits), crs)
            line = sh.shortest_line(root, local[sh.distance(local, root).argmin()])
            distance = line.length
            xy = list(core.from_metres(sh.Point(line.coords[-1]), crs).coords[0])
        return float(distance), xy

    return access


def select(x, q, access, base=None, resort=False):
    g = x["g"]
    if base is None:
        base = g
    area = core.to_metres(base, core.local_crs(g)).area / 10000
    ranked = []
    for a in q.get("trials", []):
        if "median" not in a:
            continue
        p = sh.Point(a["point"])
        if "added" in x and not x["added"].covers(p):
            continue
        road, xy = access(tuple(a["point"]))
        gate = belt.station_gate(a["votes"], area, road, base.covers(p), resort)
        ranked.append(dict(a, gate=gate, road_m=road, road=xy, base_ha=area))
    if not ranked:
        return None

    def rank(t):
        return (
            t["gate"] == "eligible",
            t["votes"] >= 12,
            t["median"] >= 150 and t["p25"] >= 135,
            crb.verdict("lidar_search", t["median"], t["p25"]) != "fail",
            t["median"],
            t["p25"],
            t["votes"],
            -t["road_m"] if t["road_m"] is not None else -1e10,
        )

    result = max(ranked, key=rank)
    result["candidates"] = len(ranked)
    result["return_status"] = crb.verdict(
        "lidar_search", result["median"], result["p25"]
    )
    return result


def route_pairs(g, t):
    ref = t["reference"]
    if not ref["path"]:
        return []
    return [(t["road"], t["point"]), (t["point"], ref["path"][0][:2])]


def cat_path(pair, crs):
    import hashlib

    return T / ("cat-" + hashlib.sha256(repr((pair, str(crs))).encode()).hexdigest())


def catworker(job):
    import snowrecon_bst as bst

    pair, crs = job
    path = cat_path(pair, crs)
    if path.exists():
        return
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        lidar, "prefetch", lambda g: None
    ), patch.object(core, "transformer", lru_cache(96)(core.transformer)):
        result = bst.cat_route(*pair, crs)
        r.save(path, result or dict(feasible=False))


def cat_jobs(work, limit):
    import snowrecon_bst as bst

    tasks = {}
    for x, t in work:
        if t and t["gate"] == "eligible" and t["return_status"] != "fail":
            crs = core.local_crs(x["g"])
            for pair in route_pairs(x["g"], t):
                path = cat_path(pair, crs)
                if not path.exists():
                    tasks[path] = pair, crs
    print("route tasks", len(tasks), flush=True)
    ready = []
    for path, (pair, crs) in tasks.items():
        gap = belt.reserve(r.keys(bst.cat_window(*pair, crs), 17), limit)
        if gap:
            r.save(path, dict(missing=gap))
        else:
            ready.append((pair, crs))
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(catworker, ready))


def terrain_path(g, t):
    return T / ("detail-" + r.gid(g) + "-" + r.gid(sh.Point(t["point"])))


def terrain_task(args):
    import snowrecon_crb_sites as sites

    g, t = args
    path = terrain_path(g, t)
    if path.exists():
        return
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        info = sites.detail(g, t)
        lift = belt.lift(g, t["point"])
        info["lift"] = lift if lift and g.covers(belt.shape(lift)) else None
        src = lidar.surface(g)
        top = 0
        sustained = []
        from rasterio.features import shapes

        for step in (2, 3, 4, 5):
            for off in lidar.OFFSETS:
                grid, tf, inside = lidar.resample(g, *src[:2], step, off)
                steep = inside & (
                    np.degrees(np.arctan(np.hypot(*np.gradient(grid, step)))) > 35
                )
                run, mask = lidar.terrain.steep_runs(grid, steep, step)
                top = max(top, float(run))
                if mask.any():
                    sustained.extend(
                        belt.shape(a)
                        for a, _ in shapes(
                            mask.astype("uint8"), mask=mask, transform=tf
                        )
                    )
        info.update(
            longest_16_m=top,
            sustained=sh.union_all(sustained).wkb_hex if sustained else None,
        )
        r.save(path, info)


def details(work):
    tasks = {
        terrain_path(x["g"], t): (x["g"], t)
        for x, t in work
        if t
        and t["gate"] == "eligible"
        and t["return_status"] != "fail"
        and not terrain_path(x["g"], t).exists()
    }
    print("terrain jobs", len(tasks), flush=True)
    with ProcessPoolExecutor(3) as pool:
        for j, _ in enumerate(pool.map(terrain_task, tasks.values())):
            if j % 40 == 0:
                belt.guard()
                print("detail", j, flush=True)


@lru_cache(None)
def source_cards():
    return r.read("crb")["cards"], r.read("hb035_tomamu")


def lot_keys(x):
    if "keys" in x:
        return x["keys"]
    a = x["row"]
    i = a["id"]
    cards, hb = source_cards()
    if i == "HB-035":
        return [hb["lots"][k]["hash"] for k in hb["blocks"][0]["lots"] + a["indices"]]
    if i == "MP-01":
        ls = cards[i]["lots"]
        return [
            l["hash"] for k, l in enumerate(ls) if l.get("base") or k in a["indices"]
        ]
    site, row = belt.p1(i)
    return [
        r.whole()["lots"][k]["hash"]
        for k in row.get("lots", site["lots"]) + a["indices"]
    ]


def database():
    parts = {}
    for path in sorted(T.glob("archive-*")):
        parts.update(pickle.loads(path.read_bytes()))
    return parts


def screen_lots(parts, items, env, osm):
    from snowrecon_batch import DOYU_POLYGONS

    path = T / "screen"
    records = r.cache("screen") if path.exists() else {}
    needed = set()
    names = list(parts)
    tree = sh.STRtree([parts[k][0] for k in names])
    for x in items:
        keys = lot_keys(x)
        if not set(keys) <= parts.keys():
            continue
        needed.update(keys)
        x["ring"] = sorted(
            names[j]
            for j in tree.query(x["g"].buffer(0.00045), predicate="intersects")
            if names[j] not in keys
        )
        needed.update(x["ring"])
    fresh = {k: parts[k] for k in sorted(needed - set(records))}
    if fresh:
        stats = r.p.describe(fresh, osm, env)
        doy = (
            sh.STRtree(
                [belt.shape(f["geometry"]) for f in r.b.read(DOYU_POLYGONS)["features"]]
            )
            if (r.ROOT / DOYU_POLYGONS).exists()
            else None
        )
        for k, a in stats.items():
            g = parts[k][0]
            if doy is not None:
                cut = sh.union_all(
                    [
                        g.intersection(doy.geometries[j])
                        for j in doy.query(g, predicate="intersects")
                    ]
                )
                if cut.area:
                    m = core.to_metres(cut, core.local_crs(g))
                    width = r.v.width(m)
                    a["overlaps"]["doyu"] = [m.area, 100 * m.area / a["area"], width]
                    if width <= 5 and a["blocks"] == ["forest_hold"]:
                        a["blocks"] = []
                    a["blocks" if width > 5 else "review"].append("doyu")
            if a["area_m"] == 0 or "ski" in a["blocks"]:
                a["kind"] = "ski interface"
            elif not a["blocks"]:
                a["kind"] = "sliver_review" if a["review"] else "clearable"
            a["geometry"] = sh.geometry.mapping(g)
            records[k] = a
        r.save(path, records)
    return records


def ring_of(x, parts):
    g = x["g"]
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    out = {}
    for k in x.get("ring", []):
        other = core.to_metres(parts[k][0], crs)
        gap = local.distance(other)
        if gap <= 30:
            out[k] = dict(
                gap_m=gap,
                shared_m=local.boundary.intersection(other.boundary).length,
                overlap_m2=local.intersection(other).area,
            )
    return out


@lru_cache(None)
def prior_base(i):
    return r.read("crb_belt")["table"].get(i, {}).get("recorded", {}).get("base")


def classify(x, parts, records, access):
    g = x["g"]
    key = r.gid(g)
    m = r.cache(x.get("name", "trial-" + key))
    a = x["row"]
    keys = lot_keys(x)
    row = dict(
        town=town(x),
        lots=keys,
        lot_count=len(keys),
        shape=key,
        km=a.get("km") or belt.distances(g),
        old_votes=a.get("max_votes"),
        surface=m.get("surface"),
        relief=m.get("relief"),
    )
    if "extension" in x:
        row["old_base"] = prior_base(a["id"])
        row.update(
            extension=x["extension"],
            parent=a["id"],
            indices=a["indices"],
            prior_iou=x.get("prior_iou"),
        )
    elif "child_of" in x:
        row.update(child_of=x["child_of"], additions=x["additions"])
        possible = []
        outside = []
        for v in m.get("trials", []):
            road, _ = access(tuple(v["point"]))
            if road is not None and road > 1000:
                outside.append((road, v["point"]))
            else:
                possible.append(v)
        if outside:
            row["road_screen"] = dict(
                count=len(outside), nearest_m=min(outside)[0], point=min(outside)[1]
            )
        m = dict(m, trials=possible)
    else:
        row.update(
            old_base=x.get("old_base"),
            source=a["source"],
            path=a["path"],
            also=[b["path"] for b in a.get("also", [])],
            upper_m=a["upper_m"],
            upper_p25=a["upper_p25"],
            fingerprint=a["key"],
        )
    amx = a.get("source") == 354
    missing = sorted(set(keys) - records.keys())
    if not missing:
        valid = [parts[k][0] for k in keys if belt.clear(records[k])]
        base = sh.union_all(valid)
        resort = any(records[k]["kind"] == "ski interface" for k in keys)
        row["land_holds"] = [k for k in keys if not belt.clear(records[k])]
    else:
        base, resort = g, False
    t = select(x, m, access, base, resort)
    row["station"] = t
    row["trial_count"] = sum(
        "added" not in x or x["added"].covers(sh.Point(v["point"]))
        for v in m.get("trials", [])
    )
    row["candidate_count"] = m.get("endpoints", len(m.get("trials", [])))
    if t:
        row["shortfalls"] = [max(0, 150 - t["median"]), max(0, 135 - t["p25"])]
    if amx or missing:
        row.update(
            status="pending_moj",
            binding="AMX only" if amx else "archive unavailable or lot unmatched",
            unmatched=missing,
        )
        if t:
            t["gate"] = "land unverified"
            t["base_ha"] = None
    elif "missing" in m or any("reason" in y for y in m.get("trials", [])):
        row.update(
            status="pending",
            binding="coverage",
            coverage=m.get("coverage"),
            keys=m.get("missing") or sorted(r.keys(g, 17)),
        )
    elif resort:
        row.update(status="fail", binding="not a lead: resort or club land")
    elif not t and row.get("road_screen"):
        row.update(
            status="fail", binding="road", road_m=row["road_screen"]["nearest_m"]
        )
    elif not t:
        row.update(
            status="fail",
            binding=(
                "no endpoint or connected minimum on addition"
                if "added" in x
                else "no station candidate"
            ),
            votes=0,
        )
    elif t["gate"] != "eligible":
        row.update(status="fail", binding=t["gate"])
    elif t["return_status"] == "fail":
        row.update(status="fail", binding="return")
    elif row["land_holds"]:
        row.update(status="fail", binding="land")
    else:
        row.update(status="check", binding="recheck")
    return row


def grow(items, rows, parts, records, limit):
    extra = []
    low = {}
    for x, a in zip(items, rows):
        if (
            "extension" in a
            or a["binding"] not in ("road", "base area")
            or a["lot_count"] >= 5
            or a["station"]["return_status"] == "fail"
            or a.get("land_holds")
        ):
            continue
        ring = a["ring"] = ring_of(x, parts)
        choices = []
        for k, v in ring.items():
            if not v["shared_m"] or not belt.clear(records[k]):
                v["reason"] = (
                    "no shared edge" if not v["shared_m"] else records[k]["kind"]
                )
                continue
            g = parts[k][0]
            if k not in low:
                missing = belt.reserve(r.keys(g, 17), limit)
                if missing:
                    low[k] = dict(missing=missing)
                else:
                    src = lidar.surface(g, masks=True)
                    low[k] = dict(coverage=src[2])
                    if src[2] == 1:
                        low[k]["low_m"] = float(src[0][src[-2]].min())
                    else:
                        low[k]["missing"] = belt.analyse(g)["missing"]
            v.update(low[k])
            ref = a["station"]["reference"]["runout"]
            if ref and "low_m" in v:
                v["delta_to_station_m"] = v["low_m"] - ref[-1][-1]
                if v["delta_to_station_m"] > 0 and not records[k]["road"]:
                    v["reason"] = "higher than station and no road contact"
                    continue
            choices.append(k)
        for n in range(1, min(2, 5 - a["lot_count"]) + 1):
            for group in itertools.combinations(choices, n):
                added = sh.union_all([parts[k][0] for k in group])
                g = x["g"].union(added)
                extra.append(
                    dict(
                        g=g,
                        row=dict(town=a["town"]),
                        keys=a["lots"] + list(group),
                        child_of=a["fingerprint"],
                        additions=list(group),
                    )
                )
    print("downhill extensions", len(extra), flush=True)
    return extra


def road_bound(g, roads):
    crs = core.local_crs(g)
    hits = roads.query(g.buffer(0.05))
    if not len(hits):
        return None
    return float(
        sh.distance(
            core.to_metres(g, crs), core.to_metres(roads.geometries.take(hits), crs)
        ).min()
    )


def expansion_pool(parents, extra, parts, roads):
    eligible = {}
    for a in parents:
        if a["binding"] != "road":
            continue
        for k, v in a.get("ring", {}).items():
            if "delta_to_station_m" not in v or v.get("reason"):
                continue
            if k not in eligible:
                eligible[k] = road_bound(parts[k][0], roads)
            v["closest_road_m"] = eligible[k]
            # Allow a metre of projection slack when screening the lot envelope.
            if eligible[k] is not None and eligible[k] > 1001:
                v["reason"] = "no station within road reach on this lot"
    return [
        x
        for x in extra
        if any(eligible.get(k) is None or eligible[k] <= 1001 for k in x["additions"])
    ]


@lru_cache(None)
def extra_access():
    return road_index(layers()[0][3])


def extra_worker(task):
    name, g, added = task
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        src = lidar.surface(g)
        if src[2] != 1:
            r.save(T / name, dict(missing=belt.analyse(g)["missing"], coverage=src[2]))
            return
        paths = belt.lines(g, src)
        points = belt.connected_minima(g, src, paths) if paths else []
        trials = []
        measure = None
        for p in points:
            if not added.covers(sh.Point(p)):
                continue
            # New downhill combinations only. The exact road veto needs no DEM replay.
            road, _ = extra_access()(tuple(p))
            if road is not None and road > 1000:
                trials.append(dict(point=p, road_m=road))
                continue
            if measure is None:
                measure = belt.station_measurer(g, src)
            v = measure(p)
            if "estimates" not in v:
                trials.append(dict(point=p, reason=v["reason"]))
            else:
                trials.append(
                    dict(
                        point=p,
                        votes=crb_station_votes(v),
                        median=v["median"],
                        p25=v["p25"],
                        estimates=v["estimates"],
                        reference=v["reference"],
                    )
                )
        r.save(
            T / name,
            dict(surface=src[4], trials=trials, relief=src[3], endpoints=len(points)),
        )


def run_extra(extra, parts, limit):
    todo = {}
    for x in extra:
        x["added"] = sh.union_all([parts[k][0] for k in x["additions"]])
        name = "added-" + r.gid(x["g"]) + "-" + r.gid(x["added"])
        x["name"] = name
        if not (T / name).exists():
            todo[name] = x
    missing = set(
        belt.reserve(set().union(*(r.keys(x["g"], 17) for x in todo.values())), limit)
    )
    tasks = []
    for name, x in todo.items():
        if gap := missing & r.keys(x["g"], 17):
            r.save(T / name, dict(missing=sorted(gap)))
        else:
            tasks.append((name, x["g"], x["added"]))
    print("extra jobs", len(tasks), flush=True)
    with ProcessPoolExecutor(3) as pool:
        for j, _ in enumerate(pool.map(extra_worker, tasks)):
            if j % 25 == 0:
                belt.guard()
                print("additions", j, flush=True)


@lru_cache(None)
def listed_towns():
    return {
        m["name"]
        for group in r.b.read(r.inputs.DOYU_TABLE)["districts"].values()
        for m in group["municipalities"]
    }


def overlay(steep, above, g):
    """Small Web Mercator display copy of the reference grid, never used to judge contact."""
    if not steep:
        return None
    import io, base64
    from PIL import Image
    from rasterio.transform import from_origin

    x, y, X, Y = core.to_metres(g, 3857).bounds
    tf = from_origin(x, Y, 3, 3)
    shapes = [
        (core.to_metres(belt.shape(p), 3857), i)
        for i, group in enumerate((steep, above), 1)
        for p in group
    ]
    codes = r.rasterize(
        shapes,
        out_shape=(int((Y - y) / 3) + 1, int((X - x) / 3) + 1),
        transform=tf,
        dtype="uint8",
    )
    img = Image.fromarray(codes).convert("P")
    img.putpalette([0, 0, 0, 128, 32, 220, 249, 80, 85])
    f = io.BytesIO()
    img.save(f, format="PNG", transparency=0)
    return dict(
        url="data:image/png;base64," + base64.b64encode(f.getvalue()).decode(),
        bounds=[
            core.transformer(3857, 4326)(*(tf * ij))[::-1]
            for ij in ((0, img.height), (img.width, 0))
        ],
    )


def review(x, a, parts, records, snow, tracks):
    g = x["g"]
    t = a["station"]
    stops = []
    needs = []
    keys = a["lots"]
    a["ring"] = ring_of(x, parts)
    geoms = [parts[k][0] for k in keys]
    refs = [parts[k][1] for k in keys]
    _, errors = match(
        dict(
            parcel_count=len(keys),
            parcels=refs,
            parcel_geometries=[sh.geometry.mapping(z) for z in geoms],
        ),
        {(ref["所在"], ref["地番"]): z for ref, z in zip(refs, geoms)},
    )
    actual = sh.union_all(geoms)
    a["archive_iou"] = actual.intersection(g).area / actual.union(g).area
    if a["archive_iou"] < 0.999999:
        errors.append("measurement footprint differs from whole lots")
    a["audit"] = errors or "ok"
    if errors:
        stops.append("MOJ audit")
    a["area_m2"] = core.to_metres(actual, core.local_crs(g)).area
    a["seams"] = r.p.tom.seams(a, geoms)
    if any(s["width_m"] > 5 for s in a["seams"]):
        stops.append("seam")
    if any(records[k]["review"] for k in keys) or a["seams"]:
        needs.append("sliver_review")
    if a["town"] in listed_towns():
        needs.append("verify-doyu")
    if a["relief"] < 150:
        stops.append("relief")
    a["snow"] = depth = snow(a["town"], t["point"])
    options = [
        extra
        for src, version, extra in (
            ("G02-12", "v1", []),
            ("G02-22", "v1", ["mesh_src=G02-22"]),
            ("G02-12", "v2", ["Kamikawa v2"]),
            ("G02-22", "v2", ["mesh_src=G02-22", "Kamikawa v2"]),
        )
        if depth[src][version]["verdict"] == "pass"
    ]
    if not options:
        stops.append("snow")
    else:
        needs.extend(options[0])
    crs = core.local_crs(g)
    data = r.cache(terrain_path(g, t).name)
    sustain = data.pop("sustained")
    steep, above = data.pop("steep"), data.pop("above")
    if not data["lift"]:
        needs.append("tbar_flag")
    a["cat"] = []
    paths = {}
    for pair in route_pairs(g, t):
        name = cat_path(pair, crs).name
        track = tracks.setdefault(name, r.cache(name))
        a["cat"].append(name)
        if track.get("missing"):
            a.setdefault("keys", []).extend(track["missing"])
        elif not track.get("feasible") or track["max_grade"] > 25:
            stops.append("cat")
        elif len(track["path"]) > 1:
            paths[name] = sh.LineString(track["path"])
    ref = t["reference"]
    if not ref["path"]:
        stops.append("no reference line")
    else:
        paths["return"] = sh.LineString(
            [v[:2] for v in ref["path"] + ref["runout"][1:]]
        )
    if sustain:
        mask = sh.from_wkb(sustain)
        data["contacts"] = {
            k: dict(touches=mask.intersects(m), crossing_m=mask.intersection(m).length)
            for k, line in paths.items()
            for m in [core.to_metres(line, crs)]
        }
        if any(v["touches"] for v in data["contacts"].values()):
            stops.append("steep contact")
        elif not a.get("keys") and "cat" not in stops and "return" in paths:
            a["warning"] = "steep terrain review"
    a["terrain"] = data
    if t["return_status"] == "discretion" and "tbar_flag" in needs:
        stops.append("T-bar and vertical misses")
    a["needs"] = needs
    a["stops"] = list(dict.fromkeys(stops))
    if a.get("keys"):
        status = "pending"
    elif errors:
        status = "pending_moj"
    elif stops:
        status = "fail"
    elif t["return_status"] == "discretion":
        status = "discretion" if not needs else "conditional"
    elif needs:
        status = "conditional"
    else:
        status = "pass"
    data["overlay"] = overlay(steep, above, g)
    a.update(
        status=status,
        binding="cat coverage" if a.get("keys") else next(iter(stops), status),
    )
    a["roles"] = {}
    for k in keys:
        lot = parts[k][0]
        roles = []
        if lot.covers(sh.Point(t["point"])):
            roles.append("base")
        if ref["path"] and lot.covers(sh.Point(ref["path"][0][:2])):
            roles.append("upper")
        if "return" in paths and lot.intersects(paths["return"]):
            roles.append("return")
        if records[k]["road"]:
            roles.append("road")
        a["roles"][k] = roles or ["adjoining"]
    a["ski_m"] = min(records[k]["area_m"] for k in keys)


def view_rows(rows, parts):
    import snowrecon_backlog_105 as sight

    rays = r.p.mid.RayCache()
    targets = {
        k: v["point"]
        for k, v in r.read("view_first")["targets"].items()
        if k in ("niseko", "rusutsu", "furano", "yotei")
    }

    def load(x, y, z):
        if z == 17 and r.path((z, x, y)).exists():
            return belt.load(x, y, z)

    views = {}
    for k in sorted({k for a in rows for k in a["lots"]}):
        path = T / ("view-" + k)
        if not path.exists():
            rays.pins = {}
            v = sight.viewpoints(parts[k][0], load, rays, targets)
            r.save(path, dict(value=v, pins=rays.pins))
        views[k] = r.cache(path.name)["value"]
    for a in rows:
        a["view"] = r.p.best_view(a["lots"], views)
    return {k: v for lot in views for k, v in r.cache("view-" + lot)["pins"].items()}


def order(a):
    return (
        a["binding"].startswith("not a lead"),
        a["lot_count"],
        min(a["km"].values()),
        -(a.get("station") or {}).get("median", 0),
        a["shape"],
    )


def choose(rows):
    """Prefer small configurations. Collapse repeated coverage and shared-lot alternatives."""
    options = sorted(
        [a for a in rows if a["status"] in {"pass", "conditional", "discretion"}],
        key=lambda x: (x["status"] != "pass", order(x)),
    )
    used = {}
    for a in options:
        sibling = next((used[k] for k in sorted(a["lots"]) if k in used), None)
        if sibling is not None:
            if sibling == a["shape"]:
                a["duplicate"] = True
            else:
                a["alternative_to"] = sibling
        else:
            for k in a["lots"]:
                used[k] = a["shape"]
    return options


def exports(rows, records):
    import snowrecon_access as access
    from snowrecon_yubari_ring import getting_there

    folder = Path(
        os.environ.get(
            "SNOWRECON_ACCESS_SOURCES", Path.home() / ".cache/snowrecon/story/access"
        )
    )
    access.sources(folder)
    shapes = {a["shape"]: sh.geometry.mapping(x["g"]) for x, a in rows}
    table = access.build(
        folder, [("crb-station", [[k, None, None, g] for k, g in shapes.items()])]
    )
    for x, a in rows:
        a["travel"] = {
            k: v[1] for k, v in getting_there(x["g"], table, a["shape"]).items()
        }
    fields = "lot_count town shape source path extension child_of binding status old_votes votes median p25 median_short_m p25_short_m base_ha road_m lon lat upper_m upper_p25 needs warning candidate_count trial_count coverage tile_keys".split()

    def line(a):
        t = a["station"] or {}
        latlon = t.get("point", [None, None])
        deficits = a.get("shortfalls", [None, None])
        return {
            k: v
            for k, v in dict(
                a,
                **t,
                lon=latlon[0],
                lat=latlon[1],
                median_short_m=deficits[0],
                p25_short_m=deficits[1],
                needs=" | ".join(a.get("needs", [])),
                tile_keys=" | ".join("/".join(map(str, k)) for k in a.get("keys", [])),
            ).items()
            if k in fields
        }

    for suffix in ("_ledger", "_review", ""):
        with (r.ROOT / "data" / ("snowrecon_crb_station" + suffix + ".csv")).open(
            "w", newline=""
        ) as f:
            w = csv.DictWriter(
                f,
                fields + ([] if suffix else ["所在", "地番", "archive_sha256"]),
                lineterminator="\n",
            )
            w.writeheader()
            for a in sorted((a for _, a in rows), key=order):
                if not suffix:
                    if (
                        a["status"] == "pass"
                        and not a.get("alternative_to")
                        and not a.get("duplicate")
                        and not a.get("warning")
                    ):
                        for k in a["lots"]:
                            lot = records[k]
                            w.writerow(
                                dict(line(a), **lot["ref"], archive_sha256=lot["pin"])
                            )
                elif (
                    suffix == "_ledger"
                    or a["status"] == "pending_moj"
                    or a.get("warning")
                    or (a.get("station") or {}).get("return_status") == "discretion"
                ):
                    w.writerow(line(a))


def finish(items, rows, parts, records, limit):
    tasks = [(x, a) for x, a in zip(items, rows) if a["status"] == "check"]
    work = [(x, a["station"]) for x, a in tasks]
    cat_jobs(work, limit)
    details(work)
    tracks = {}
    snow = r.p.mesh_rows(set(r.p.climate.mesh_code(*t["point"][::-1]) for x, t in work))
    for j, (x, a) in enumerate(tasks):
        review(x, a, parts, records, snow, tracks)
        if j % 100 == 0:
            print("review", j, flush=True)
    cards = choose(rows)
    ray_pins = view_rows(cards, parts)
    exports(list(zip(items, rows)), records)
    selected = {
        k for a in rows for k in list(a["ring"] if "ring" in a else []) + a["lots"]
    }
    return dict(
        rows=rows,
        tracks=tracks,
        parcels={k: records[k] for k in sorted(selected & records.keys())},
        views=ray_pins,
        cards=list(dict.fromkeys(a["shape"] for a in cards)),
        counts=dict(collections.Counter(a["status"] for a in rows)),
        rule10="Mapped operating area and piste intersections held. Club and resort ownership, improvements, assessment, winter rights and sale unknown. Registry lookup required before grouping.",
        method="Only positive drops with a legal connector count. The 12-grid vote precedes the unrounded 150 / 135 m return test. One shortfall up to 5 m requires every other gate. The old component vote is context only. Measurements are alternatives, not cumulative sites.",
    )


def restore_extensions(items, parts):
    """Reassemble from pinned whole lots, avoiding display simplification in the old additions."""
    for x in items:
        if "extension" not in x:
            continue
        keys = lot_keys(x)
        if not set(keys) <= parts.keys():
            continue
        n = len(x["row"]["indices"])
        assert len(keys) == x["row"]["lot_count"] <= 5 and n in (1, 2)
        exact = sh.union_all([parts[k][0] for k in keys])
        x["prior_iou"] = exact.intersection(x["g"]).area / exact.union(x["g"]).area
        x["g"] = exact
        x["added"] = sh.union_all([parts[k][0] for k in keys[-n:]])


def sweep(limit):
    belt.phase("review")
    items = jobs()
    belt.phase("archives")
    archives(items)
    env, osm = layers()
    parts = database()
    restore_extensions(items, parts)
    runjobs(items, limit)
    records = screen_lots(parts, items, env, osm)
    access = road_index(env[3])
    rows = [classify(x, parts, records, access) for x in items]
    belt.phase("adjoining lower lots")
    extra = expansion_pool(
        rows, grow(items, rows, parts, records, limit), parts, env[3]
    )
    run_extra(extra, parts, limit)
    records = screen_lots(parts, items + extra, env, osm)
    rows.extend(classify(x, parts, records, access) for x in extra)
    belt.phase("recheck")
    return finish(items + extra, rows, parts, records, limit)


def main():
    p = argparse.ArgumentParser()
    for key in ("controls", "review", "extensions"):
        p.add_argument("--" + key, action="store_true", required=key == "controls")
    p.add_argument(
        "--max-new-tiles",
        type=int,
        default=3000,
        choices=range(3001),
        metavar="0..3000",
    )
    args = p.parse_args()
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        out = controls(args.max_new_tiles)
        failures = diagnostics(out)
        if failures:
            raise SystemExit("Control mismatch: " + str(failures))
        if not (args.review and args.extensions):
            print("All controls reproduced")
            return
        results = sweep(args.max_new_tiles)
        held = {tuple(k) for a in results["rows"] for k in a.get("keys", [])}
        report = dict(
            coverage_pins={
                "/".join(map(str, k)): (
                    r.view.digest(r.path(k)) if r.path(k).is_file() else None
                )
                for k in sorted(held)
            },
            **results,
            controls=out,
            failed=failures,
            scope="Survey only. HB-035 must reproduce its recorded station and no alternative may pass.",
            decision="One vote for each of 16 grids with positive in-band drop connected to the station via the CR-B runout and final connector. Require at least 12 votes. For controls retain the recorded point alongside the six D1 endpoints and connected minima.",
            manifest={
                f.name: r.view.digest(f) if f.stat().st_size else "404"
                for f in sorted(T.glob("dem1a_png-*.png"))
            },
        )
        r.save(
            r.D / "snowrecon_crb_station.json",
            r.inputs.stamped(r.inputs.CRB_STATION, report),
        )
        belt.phase("published")


if __name__ == "__main__":
    main()
