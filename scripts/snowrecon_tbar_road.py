"""Run 139. Fixed-station lift diagnostics and public road review, survey only."""

import argparse, collections, csv, hashlib, itertools, json, os, pickle
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import shapely as sh

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr139")
import snowrecon_crb_station as s
from snowrecon_crb_station import T, r, belt, core, lidar
import snowrecon_bst as bst
import snowrecon_tbar as lift
import snowrecon_p1_bnb as bnb

scan = r.b.scan
D = r.ROOT / "data"
NAME = "snowrecon_tbar_road"
MANIFEST = D / "snowrecon_gsi_rdcl_manifest_r139.json"
SEED = "e277c59f7a5b653dd2943163080356701c9f801b"


def source():
    return r.read("crb_station")


def union(keys, parts):
    return sh.union_all([parts[k][0] for k in keys])


def parts_of(d):
    return {
        k: (belt.shape(l["geometry"]), l["ref"], l["pin"])
        for k, l in d["parcels"].items()
    }


def phase(label):
    T.mkdir(parents=True, exist_ok=True)
    belt.phase(label)


def seeds(d):
    seen = set()
    for j, a in enumerate(d["rows"]):
        if a["status"] == "conditional":
            if a["shape"] in seen:
                continue
            seen.add(a["shape"])
        elif a["binding"] != "T-bar and vertical misses":
            continue
        yield j, a


def diagnose(g, point, digest=None):
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    src = lidar.surface(g)
    if digest:
        assert digest == src[4], (digest, src[4])
    if src[2] != 1:
        return dict(reason="coverage", keys=belt.analyse(g)["missing"], coverage=src[2])
    grid, tf, _ = lidar.resample(g, *src[:2], 3)
    q = bst.lift_line(local, grid, tf, crs, point, fixed_base=True, diagnose=True)
    reason = q["reason"]
    line = q.get("line")
    path = (
        core.to_metres(sh.LineString(line), crs)
        if line
        else core.to_metres(sh.Point(point), crs)
    )
    clearance = local.boundary.distance(path) if local.covers(path) else 0.0
    info = dict(
        reason=reason or "fit", line=line, clearance_m=clearance, surface=src[4]
    )
    if line:
        length = q["length"]
        z = np.array(q["profile"])
        gain = z[-1] - z[0]
        slopes = np.degrees(np.arctan(np.diff(z) * (len(z) - 1) / length))
        avg = np.degrees(np.arctan2(gain, length))
        cross = np.degrees(
            np.arctan(np.abs(np.diff(q["sides"], axis=0)) / (2 * lift.CLEARANCE))
        ).max()
        info.update(
            length_m=length,
            gain_m=gain,
            min_deg=slopes.min(),
            max_deg=slopes.max(),
            avg_deg=avg,
            cross_deg=cross,
        )
        gaps = dict(
            short=lift.TBAR_MIN_LEN - length,
            long=length - lift.TBAR_MAX_LEN,
            gain=lift.TBAR_MIN_GAIN - gain,
            avg=max(lift.TBAR_MIN_AVG - avg, avg - lift.TBAR_MAX_AVG),
            pitch=max(-slopes.min(), slopes.max() - lift.TBAR_MAX_PITCH),
            cross=cross - lift.TBAR_MAX_CROSS,
        )
    else:
        gaps = {}
    info["margin"] = (
        max(
            0.0,
            gaps.get(
                reason, lift.CLEARANCE - clearance if reason == "clearance" else 0.0
            ),
        )
        if reason != "no_pair"
        else None
    )
    info["unit"] = "degrees" if reason in ("avg", "pitch", "cross") else "m"
    info["kind"] = (
        "fit"
        if not reason
        else (
            "land"
            if reason in ("clearance", "no_pair")
            else "terrain" if reason in ("pitch", "cross") else "either"
        )
    )
    return info


def work(job):
    g, p, digest, name = job
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        r.save(T / name, diagnose(g, p, digest))


def compute(tasks):
    todo = {job[-1]: job for job in tasks if not (T / job[-1]).exists()}
    print("lift jobs", len(todo), flush=True)
    with ProcessPoolExecutor(4) as pool:
        for i, _ in enumerate(pool.map(work, todo.values())):
            if i % 100 == 0:
                belt.guard()
                print("lift", i, flush=True)


def census(d, parts, limit):
    phase("lift")
    tasks = []
    for j, a in seeds(d):
        g = union(a["lots"], parts)
        assert r.gid(g) == a["shape"]
        tasks.append((g, a["station"]["point"], a["surface"], "seed-" + str(j)))
    assert len(tasks) == 702
    assert not belt.reserve(set().union(*(r.keys(g, 17) for g, *_ in tasks)), limit)
    compute(tasks)
    out = {j: r.cache("seed-" + str(j)) for j, a in seeds(d)}
    for j, q in out.items():
        a = d["rows"][j]
        assert (q["reason"] == "fit") == bool(a["terrain"]["lift"]), (j, q["reason"])
    print(collections.Counter(x["reason"] for x in out.values()))
    return out


def point(a):
    return (a["station"] or a["road_screen"])["point"]


def road_check(d, limit):
    phase("roads")
    points = sorted({tuple(point(a)) for a in d["rows"] if a["binding"] == "road"})
    windows = {p: scan.zone(sh.Point(p), 1500) for p in points}
    keys = set()
    for mask in windows.values():
        w, b, e, n = mask.bounds
        x, y = map(int, core.tile_xy(n, w, 16))
        X, Y = map(int, core.tile_xy(b, e, 16))
        keys.update(f"16/{i}/{j}" for i in range(x, X + 1) for j in range(y, Y + 1))
    assert len(keys) <= limit
    print("road tiles", len(keys))
    with ThreadPoolExecutor(4) as pool:
        raw = dict(zip(sorted(keys), pool.map(scan.road_tile, sorted(keys))))
    pins = {}
    path = T / "osm-roads"
    if not path.exists():
        classes = []
        mask = sh.union_all([sh.Point(p).buffer(0.06) for p in points])
        sh.prepare(mask)
        osm = scan.road_index(classes=classes, mask=mask)
        path.write_bytes(pickle.dumps((osm, classes)))
    osm, classes = pickle.loads(path.read_bytes())

    def nearest(p, tree):
        if not len(tree.geometries):
            return None
        crs = core.local_crs(sh.Point(p))
        root = core.to_metres(sh.Point(p), crs)
        lines = core.to_metres(tree.geometries, crs)
        j = int(sh.distance(root, lines).argmin())
        line = sh.shortest_line(root, lines[j])
        return dict(
            distance_m=line.length,
            point=list(core.from_metres(sh.Point(line.coords[-1]), crs).coords[0]),
            **(dict(highway=classes[j]) if tree is osm else tree.rdcl[j]),
        )

    table = {}
    with patch.object(scan, "road_tile", raw.__getitem__):
        for p in points:
            window = {}
            gsi = scan.gsi_road_index(windows[p], manifest=window)
            pins.update(window)
            a, b = nearest(p, osm), nearest(p, gsi)
            # Replay the public-road branch used by bst.evaluate at this CR-B station.
            test = r.b.access(
                p,
                scan.gsi_road_index(
                    scan.zone(sh.Point(p), min(1000, a["distance_m"]) + 5),
                    manifest=pins,
                ),
                details=True,
            )
            if b and b["distance_m"] <= 1000:
                assert test and abs(test["distance_m"] - b["distance_m"]) < 1e-6
            best, src = (
                (b, "gsi_rdcl")
                if b and b["distance_m"] < a["distance_m"]
                else (a, "osm")
            )
            table[p] = dict(
                station=p,
                osm=a,
                gsi=b,
                tiles=sorted(window),
                absent=sum(v == "404" for v in window.values()),
                eligible_segments=len(gsi.geometries),
                road_m=best["distance_m"],
                road=best["point"],
                source=src,
                gate=best["distance_m"] <= 1000,
            )
    assert set(pins) == keys
    r.save(MANIFEST, dict(sorted(pins.items())))
    rows = {
        j: dict(table[tuple(point(a))])
        for j, a in enumerate(d["rows"])
        if a["binding"] == "road"
    }
    print(
        "road",
        len(rows),
        collections.Counter((a["gate"], a["source"]) for a in rows.values()),
    )
    return rows


def replay(task):
    name, g = task
    with r.guard(), patch.object(lidar, "load", belt.load):
        v = belt.analyse(g)
        r.save(T / name, {k: v[k] for k in ("coverage", "digest", "missing") if k in v})


def closure(d, parts, limit):
    phase("tiles")
    rows = {j: a for j, a in enumerate(d["rows"]) if a["binding"] == "coverage"}
    keys = {tuple(k) for a in rows.values() for k in a["keys"]}
    assert {"/".join(map(str, k)) for k in keys} == set(d["coverage_pins"])
    belt.reserve(keys, limit, refresh=True)
    todo = {}
    for a in rows.values():
        name = "coverage-" + a["shape"]
        if not (T / name).exists():
            todo[name] = union(a["lots"], parts)
    assert not belt.reserve(set().union(*(r.keys(g, 17) for g in todo.values())), limit)
    print("coverage replay", len(todo))
    with ProcessPoolExecutor(4) as pool:
        for i, _ in enumerate(pool.map(replay, todo.items())):
            if i % 100 == 0:
                belt.guard()
                print("coverage", i, flush=True)
    out = {j: r.cache("coverage-" + a["shape"]) for j, a in rows.items()}
    print(collections.Counter(q["coverage"] == 1 for q in out.values()))
    return out


def prior_sets():
    return {
        tuple(sorted(seed["lots"] + [a["fingerprint"] for a in v["added"]]))
        for seed in r.read("lift_growth")["seeds"]
        for v in seed["variants"]
    }


def schedule(d, parts, lifts):
    phase("growth")
    prior = prior_sets()
    records = d["parcels"]
    cached = set()
    pins = {a["sha256"]: r.v.CACHE / Path(a["url"]).name for a in r.b.read(r.view.MOJ)}
    for k in {
        key for j in lifts for key in d["rows"][j]["lots"] + list(d["rows"][j]["ring"])
    }:
        g, ref, pin = parts[k]
        if pin not in cached:
            if not pins[pin].exists() or r.view.digest(pins[pin]) != pin:
                continue
            cached.add(pin)
        assert r.p.c.digest(g) == k

    def rank(j):
        a = d["rows"][j]
        towns = ["仁木町", "壮瞥町", "小樽市", "伊達市", "美瑛町", "札幌市", "古平町"]
        return (towns.index(a["town"]), a["lot_count"], min(a["km"].values()), j)

    ledger = {}
    trials = []
    jobs = {}
    for j in sorted(lifts, key=rank):
        q = lifts[j]
        a = d["rows"][j]
        g = union(a["lots"], parts)
        crs = core.local_crs(g)
        local = core.to_metres(g, crs)
        point0 = point(a)
        pt = core.to_metres(sh.Point(point0), crs)
        line = q["line"] or [point0, a["station"]["reference"]["path"][0][:2]]
        bearing = core.to_metres(sh.LineString(line), crs)
        cap = 5 - a["lot_count"]
        info = ledger[j] = dict(neighbours={}, attempts=[], skipped=[])
        if q.get("kind") not in ("either", "land") or cap == 0:
            info["stop"] = "lot cap" if not cap else q.get("kind", q["reason"])
            continue
        pool = []
        for k, v in a["ring"].items():
            lot = core.to_metres(parts[k][0], crs)
            reason = None
            if parts[k][2] not in cached:
                reason = "archive_unavailable"
            elif not v["shared_m"]:
                reason = "no shared edge"
            elif not belt.clear(records[k]):
                reason = records[k]["kind"]
            elif lot.area > local.area * 0.5:
                reason = "area cap"
            info["neighbours"][k] = dict(
                reason=reason,
                area_pct=100 * lot.area / local.area,
                bearing_m=lot.distance(bearing),
                station_m=lot.distance(pt),
            )
            if reason is None:
                pool.append(k)
        if not set(parts[k][2] for k in a["lots"]) <= cached:
            info["stop"] = "archive_unavailable"
            continue
        choices = []
        for n in range(1, min(cap, len(pool)) + 1):
            for group in itertools.combinations(sorted(pool), n):
                keys = tuple(sorted(a["lots"] + list(group)))
                outline = union(keys, parts)
                m = core.to_metres(outline, crs)
                pct = 100 * (m.area / local.area - 1)
                v = dict(
                    added=group,
                    area_pct=pct,
                    lots=len(keys),
                    clearance_m=m.boundary.distance(pt),
                )
                if keys in prior or pct > 50:
                    info["skipped"].append(
                        dict(v, reason="Run 106/109" if keys in prior else "area cap")
                    )
                    continue
                choices.append(
                    (
                        (
                            min(info["neighbours"][k]["bearing_m"] for k in group),
                            -v["clearance_m"],
                            n,
                            group,
                        ),
                        outline,
                        v,
                    )
                )
        for i, (_, outline, v) in enumerate(sorted(choices, key=lambda t: t[0])):
            if i >= 40:
                info["skipped"].append(dict(v, reason="40 variant cap"))
                continue
            info["attempts"].append(len(trials))
            name = "growth-" + r.gid(outline) + "-" + r.gid(sh.Point(point0))
            trials.append(dict(v, seed=j, shape=r.gid(outline), job=name))
            jobs[name] = (outline, point0, None, name)
        if not choices:
            info["stop"] = "no eligible addition"
    print("growth", len(trials), len(jobs), flush=True)
    return ledger, trials, jobs


def growth(d, parts, lifts, limit):
    ledger, trials, jobs = schedule(d, parts, lifts)
    # Search never samples terrain when the fixed point fails the 10 m inset.
    todo = []
    for g, p, digest, name in jobs.values():
        if (T / name).exists():
            continue
        crs = core.local_crs(g)
        m = core.to_metres(g, crs)
        pt = core.to_metres(sh.Point(p), crs)
        if m.boundary.distance(pt) < lift.CLEARANCE - 1e-7 and not m.buffer(
            -lift.CLEARANCE
        ).covers(pt):
            fit, q = lift.search(m, None, pt.coords[0], fixed_base=True, diagnose=True)
            assert fit is None and q["reason"] == "clearance"
            gap = m.boundary.distance(pt)
            r.save(
                T / name,
                dict(
                    reason="clearance",
                    kind="land",
                    line=None,
                    clearance_m=gap,
                    margin=max(0.0, lift.CLEARANCE - gap),
                    unit="m",
                ),
            )
        else:
            todo.append((g, p, digest, name))
    missing = set(belt.reserve(set().union(*(r.keys(g, 17) for g, *_ in todo)), limit))
    for g, _, _, name in todo:
        if gap := missing & r.keys(g, 17):
            r.save(T / name, dict(reason="coverage", keys=sorted(gap)))
    compute(todo)
    for v in trials:
        v["lift"] = r.cache(v.pop("job"))
    print("growth limits", collections.Counter(a["lift"]["reason"] for a in trials))
    return ledger, trials


def snow(a):
    p = point(a)
    z = core.elev_at(*p, loader=lambda z, x, y: belt.load(x, y, z), zoom=17)
    stub = dict(low=p, base_m=float(z), snow=a["snow"])
    meshes = {k: a["snow"][k]["cm"] for k in ("G02-12", "G02-22")}
    obs, pins = bnb.snow(r.p, {a["shape"]: dict(original=stub, snow=dict(mesh=meshes))})
    q = obs[a["shape"]]
    q["normals"] = {
        k: dict(
            cm=v,
            required_cm=stub["snow"][k]["v1"]["required_cm"],
            adjusted_margin_cm=(
                q.get("adjusted_cm") - stub["snow"][k]["v1"]["required_cm"]
                if "adjusted_cm" in q
                else None
            ),
        )
        for k, v in meshes.items()
    }
    return dict(evidence=q, pins=pins)


def access_gate(d, parts, roads, limit):
    # A lift is necessary even when the station's prior road miss short-circuited its terrain test.
    tasks = []
    for j, q in roads.items():
        a = d["rows"][j]
        if q["gate"]:
            raise ValueError("New road admission requires full station replay")
        if q["road_m"] > 1250:
            q["growth_stop"] = "over 1250 m"
        elif a["lot_count"] == 5:
            q["growth_stop"] = "lot cap"
        else:
            tasks.append(
                (union(a["lots"], parts), point(a), a["surface"], "access-" + str(j))
            )
    assert not belt.reserve(set().union(*(r.keys(g, 17) for g, *_ in tasks)), limit)
    compute(tasks)
    for *_, name in tasks:
        j = int(name.split("-")[1])
        q = roads[j]
        q["lift"] = r.cache(name)
        if q["lift"]["reason"] == "fit":
            p = q["station"]
            q["snow"] = r.p.mesh_rows({r.p.climate.mesh_code(*p[::-1])})(
                d["rows"][j]["town"], p
            )
            assert q["snow"]["G02-12"]["v1"]["verdict"] == "fail", (
                "recheck adjoining access lot",
                j,
            )
            q["growth_stop"] = "snow"
        else:
            q["growth_stop"] = "lift " + q["lift"]["reason"]
    return roads


def verify_fit(d, parts, v, limit):
    phase("whole-site recheck")
    seed = d["rows"][v["seed"]]
    keys = seed["lots"] + list(v["added"])
    g = union(keys, parts)
    x = dict(row=dict(town=seed["town"]), keys=keys, g=g)
    s.archives([x])
    archive = s.database()
    assert all(
        k in archive
        and parts[k][1:] == archive[k][1:]
        and archive[k][0].equals(parts[k][0])
        for k in keys
    )
    env, osm = s.layers()
    records = s.screen_lots(archive, [x], env, osm)
    assert all(belt.clear(records[k]) for k in keys)
    src = lidar.surface(g)
    p = point(seed)
    measured = belt.station_measurer(g, src)(p)
    trial = dict(
        point=p,
        votes=s.crb_station_votes(measured),
        **{k: measured[k] for k in ("median", "p25", "reference", "estimates")},
    )
    station = s.select(x, dict(trials=[trial]), s.road_index(env[3]))
    assert station["gate"] == "eligible" and station["return_status"] == "pass"
    a = dict(
        shape=v["shape"],
        lots=keys,
        lot_count=len(keys),
        town=seed["town"],
        relief=src[3],
        station=station,
        km=belt.distances(g),
        surface=src[4],
    )
    s.cat_jobs([(x, station)], limit)
    s.details([(x, station)])
    tracks = {}
    s.review(
        x, a, archive, records, r.p.mesh_rows({r.p.climate.mesh_code(*p[::-1])}), tracks
    )
    assert (
        a["terrain"]["lift"]
        and a["audit"] == "ok"
        and not a["stops"]
        and set(a["needs"]) < set(seed["needs"])
        and "tbar_flag" not in a["needs"]
    )
    old = next(
        (
            z
            for z in d["rows"]
            if z["shape"] == a["shape"] and z["station"] and point(z) == p
        ),
        None,
    )
    # A previously measured shape keeps its exact #322 distances and view rays.
    assert (
        old
        and old["station"]["estimates"] == station["estimates"]
        and old["surface"] == src[4]
    )
    a.update(travel=old["travel"], view=old["view"], known=True)
    import snowrecon_crb_sites as sites

    info = sites.detail(
        g, dict(reference=dict(path=a["terrain"]["lift"]["coordinates"], runout=[]))
    )
    a["above_lift_m2"] = info["above_m2"]
    a["lift_overlay"] = s.overlay(info["steep"], info["above"], g)
    a["added"] = v["added"]
    a["lift"] = v["lift"]
    a["jma"] = snow(a)
    return dict(
        site=a, tracks=tracks, parcels={k: records[k] for k in keys + list(a["ring"])}
    )


def ledger(d, lifts, variants, roads, tiles):
    byshape = {
        d["rows"][j]["shape"]: j
        for j in lifts
        if d["rows"][j]["status"] == "conditional"
    }
    for j, a in enumerate(d["rows"]):
        diag = (
            j
            if j in lifts
            else byshape.get(a["shape"]) if a["status"] == "conditional" else None
        )
        t = a["station"] or {}
        info = dict(
            seed=j,
            shape=a["shape"],
            town=a["town"],
            count=a["lot_count"],
            status=a["status"],
            binding=a["binding"],
            median=t.get("median"),
            p25=t.get("p25"),
            road_m=t.get("road_m", a.get("road_m")),
            diagnostic=diag,
        )
        if diag is not None:
            q = lifts[diag]
            assert q["surface"] == a["surface"] and (q["reason"] == "fit") == bool(
                a["terrain"]["lift"]
            )
            info.update(limit=q["reason"], margin=q["margin"], unit=q["unit"])
        if j in roads:
            info.update(road_m=roads[j]["road_m"], access_stop=roads[j]["growth_stop"])
        if j in tiles:
            q = tiles[j]
            assert q["coverage"] < 1 and sorted(map(tuple, q["missing"])) == sorted(
                map(tuple, a["keys"])
            )
            info.update(
                coverage=q["coverage"],
                missing=" ".join("/".join(map(str, k)) for k in q["missing"]),
            )
        yield info
    for i, v in enumerate(variants):
        a = d["rows"][v["seed"]]
        q = v["lift"]
        reason = q["reason"]
        yield dict(
            seed=v["seed"],
            variant=i,
            shape=v["shape"],
            town=a["town"],
            count=v["lots"],
            status={"fit": "conditional", "coverage": "pending"}.get(reason, "fail"),
            binding="known G02-22 layout" if reason == "fit" else reason,
            limit=reason,
            margin=q.get("margin"),
            unit=q.get("unit"),
            coverage=q.get("coverage"),
            missing=" ".join("/".join(map(str, k)) for k in q.get("keys", [])),
        )


def export(report):
    a = report["fit"]["site"]
    fields = (
        "lot_count town shape 所在 地番 median p25 road_m length_m gain_m needs".split()
    )
    for suffix in ("", "_review", "_ledger"):
        rows = []
        if suffix == "_ledger":
            rows = report["ledger"]
            fields = list(dict.fromkeys(k for x in rows for k in x))
        elif suffix == "_review":
            assert a["needs"] == ["mesh_src=G02-22"]
            for k in a["lots"]:
                rows.append(
                    dict(
                        lot_count=a["lot_count"],
                        town=a["town"],
                        shape=a["shape"],
                        **report["fit"]["parcels"][k]["ref"],
                        **{k: a["station"][k] for k in ("median", "p25", "road_m")},
                        **{k: a["lift"][k] for k in ("length_m", "gain_m")},
                        needs=a["needs"][0],
                    )
                )
        with (D / (NAME + suffix + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    r.save(r.D / (NAME + ".json"), r.inputs.stamped(r.inputs.TBAR_ROAD, report))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--phases", choices=["lift,growth,road,tiles,snow"], required=True
    )
    parser.add_argument("--max-new-tiles", type=int, default=2500)
    parser.add_argument("--max-road-tiles", type=int, default=1500)
    args = parser.parse_args()
    limit = args.max_new_tiles
    assert 0 <= limit <= 2500 and 0 <= args.max_road_tiles <= 1500
    with r.guard(), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ), patch.object(lidar, "load", belt.load):
        d = source()
        parts = parts_of(d)
        lifts = census(d, parts, limit)
        plans, variants = growth(d, parts, lifts, limit)
        roads = access_gate(d, parts, road_check(d, args.max_road_tiles), limit)
        tiles = closure(d, parts, limit)
        (winner,) = [v for v in variants if v["lift"]["reason"] == "fit"]
        fit = verify_fit(d, parts, winner, limit)
        phase("snow and publication")
        rows = list(ledger(d, lifts, variants, roads, tiles))
        pins = {
            p.name: r.view.digest(p) if p.stat().st_size else "404"
            for p in sorted(T.glob("dem1a_png-*.png"))
        }
        assert len(pins) <= limit
        report = dict(
            seed=SEED,
            lifts=lifts,
            plans=plans,
            variants=variants,
            roads=roads,
            tiles=tiles,
            fit=fit,
            ledger=rows,
            manifest=pins,
            rule10=d["rule10"],
            method="Fixed CR-B station. If the base fails the 10 m inset there is no line. In that case the return upper point guides growth. The 40-trial cap applies after area and previous-search exclusions. Survey only. JMA evidence does not change snow policy.",
        )
        export(report)
        print(
            len(rows),
            "ledger rows",
            len(pins),
            "DEM tiles",
            fit["site"]["jma"]["evidence"]["adjusted_cm"],
            "adjusted cm",
        )


if __name__ == "__main__":
    main()
