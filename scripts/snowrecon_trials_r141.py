"""Run 141 whole-lot neighbour trials and capped-pair continuation."""

import os, pickle

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr141")
from pathlib import Path
from unittest.mock import patch
from functools import lru_cache
import snowrecon_free_base as m
from snowrecon_free_base import r, T, prev, s, belt, sh, core, lidar, np


def seeds():
    return {
        k: a for k, a in r.read("free_base")["cards"].items() if a["status"] == "pass"
    }


def archives():
    for pin in r.b.read(r.view.MOJ):
        name = Path(pin["url"]).name
        if name[:5] in ("01203", "01575"):
            p = r.v.CACHE / name
            assert (
                p.stat().st_size == pin["bytes"] and r.view.digest(p) == pin["sha256"]
            )
    d = prev.source()
    parts = prev.parts_of(d)
    return m.inventory(d, parts)


def buildings(area):
    import osmium

    path = T / "buildings"
    if not path.exists():
        p = r.b.routes.CACHE / "osm/hokkaido.osm.pbf"
        assert (
            r.view.digest(p)
            == r.b.read(r.inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
        )
        objects = []
        for w in (
            osmium.FileProcessor(p)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter("building"))
        ):
            if not w.is_closed() or w.tags.get("building") == "no":
                continue
            n = w.nodes[0]
            if not area.contains(sh.Point(n.lon, n.lat)):
                continue
            objects.append(sh.make_valid(sh.Polygon([(n.lon, n.lat) for n in w.nodes])))
        path.write_bytes(pickle.dumps(objects))
    return sh.STRtree(pickle.loads(path.read_bytes()))


def plans(v, parts):
    trials = []
    tasks = {}
    near = {}
    for k, a in v.items():
        if a["town"] != "小樽市":
            continue
        g = m.geometry(a, parts)
        ring = s.ring_of(dict(g=g, ring=sorted(set(parts) - set(a["lots"]))), parts)
        assert set(a["ring"]) == set(ring)
        near[k] = {i: q for i, q in ring.items() if q["gap_m"] <= 5}
        for i in near[k]:
            for remove in [None, *a["lots"]]:
                lots = sorted(set(a["lots"] + [i]) - {remove})
                h = prev.union(lots, parts)
                gid = r.gid(h)
                t = dict(parent=k, add=i, remove=remove, shape=gid, lots=lots)
                trials.append(t)
                if len(lots) > 5:
                    t["stop"] = "6 lots > 5"
                    continue
                tasks.setdefault(
                    gid,
                    dict(
                        shape=gid,
                        lots=lots,
                        town=a["town"],
                        lot_count=len(lots),
                        km=a["km"],
                        station=a["station"],
                    ),
                )
    return trials, tasks, near


def run_task(job):
    g, a = job
    with patch.object(lidar, "load", belt.load), r.guard():
        src = lidar.surface(g)
        if src[2] != 1:
            return dict(coverage=src[2])
        a["surface"] = src[4]
        out = m.measure_shape((g, a))
        out.update(surface=src[4], relief=src[3])
        return out


def trial_sweep(tasks, parts):
    todo = []
    for k, a in tasks.items():
        if (T / k).exists():
            continue
        g = m.geometry(a, parts)
        missing = belt.reserve(r.keys(g, 17), 0)
        if missing:
            r.save(T / k, dict(missing=missing))
        else:
            todo.append((g, a))
    with m.ProcessPoolExecutor(4) as pool:
        for (g, a), q in zip(todo, pool.map(run_task, todo)):
            r.save(T / a["shape"], q)
            print(a["shape"][:10], q.get("fit_count"), q.get("coverage"), flush=True)


def survey():
    v = seeds()
    pistes, env, osm = archives()
    parts = s.database()
    trials, tasks, near = plans(v, parts)
    trial_sweep(tasks, parts)
    items = {
        k: dict(g=m.geometry(a, parts), keys=a["lots"], row=dict(town=a["town"]))
        for k, a in tasks.items()
    }
    records = s.screen_lots(parts, list(items.values()), env, osm)
    reports = {k: r.cache(k) for k in tasks}
    r.p.travel(tasks, parts)
    areas = sh.STRtree([g for _, g in osm["area"]])
    codes = {
        r.p.climate.mesh_code(*t["point"][::-1])
        for q in reports.values()
        for t in q.get("stations", [])
    }
    snow = r.p.mesh_rows(codes)
    queues = {}
    cards = {}
    tracks = {}
    for k, a in tasks.items():
        q = reports[k]
        g = items[k]["g"]
        a.update(km=belt.distances(g), relief=q["relief"])
        q.update(lots=a["lots"], travel=a["travel"], km=a["km"])
        local = core.to_metres(g, core.local_crs(g))
        q["pieces"] = len(sh.get_parts(local))
        q["gaps_m"] = (
            [
                min(p.distance(o) for j, o in enumerate(sh.get_parts(local)) if j != i)
                for i, p in enumerate(sh.get_parts(local))
            ]
            if q["pieces"] > 1
            else []
        )
        q["land_blocks"] = {
            l: records[l]["blocks"] for l in a["lots"] if not belt.clear(records[l])
        }
        if q["fit_count"]:
            queues[k] = m.candidates(a, items[k], q, env[3], snow)
    while queues:
        batch = {k: reports[k]["stations"][q.pop(0)] for k, q in queues.items()}
        m.routes([(items[k], t) for k, t in batch.items()], 0)
        for k, t in batch.items():
            q = reports[k]
            z = m.review(
                tasks[k], items[k], t, q, parts, records, snow, tracks, pistes, areas
            )
            for stop, failed in [
                ("land", bool(q["land_blocks"])),
                ("disconnected", q["pieces"] > 1),
            ]:
                if failed:
                    z["stops"].append(stop)
                    z.update(status="fail", binding=z["stops"][0])
            t["checks"] = dict(status=z["status"], stops=z["stops"], needs=z["needs"])
            if k not in cards or z["status"] in ("pass", "discretion"):
                cards[k] = z
            if (
                z["status"] == "pass"
                or not queues[k]
                or q["pieces"] > 1
                or q["land_blocks"]
                or q["stations"][queues[k][0]]["return_status"] == "fail"
            ):
                del queues[k]
    for k, a in cards.items():
        if a["status"] == "pass":
            a["notice"] = "gate pass, rule-10 registry check pending"
            a["jma"] = prev.snow(a)
        for t in reports[k]["stations"]:
            if t != a["station"]:
                t.pop("reference", None)
    for t in trials:
        if "stop" in t:
            continue
        k = t["shape"]
        q = reports[k]
        t.update(
            status=cards[k]["status"] if k in cards else "fail",
            reason=cards[k]["binding"] if k in cards else q["reason"],
        )

        def metrics(x):
            return dict(
                height=x["lift"]["base_m"],
                median=x["station"]["median"],
                p25=x["station"]["p25"],
                road=x["station"]["road_m"],
                steep=x["terrain"]["steep_pct"],
                longest=x["terrain"]["longest_16_m"],
                above_lift=x["above_lift_m2"],
                above_return=x["terrain"]["above_m2"],
                snow=x["snow"]["G02-12"]["cm"],
            )

        t["delta"] = (
            {
                key: n - metrics(v[t["parent"]])[key] if n is not None else None
                for key, n in metrics(cards[k]).items()
            }
            if k in cards
            else None
        )
    used = {i for x in items.values() for i in x["keys"] + x.get("ring", [])}
    out = dict(
        trials=trials,
        reports=reports,
        cards=cards,
        near=near,
        tracks=tracks,
        parcels={i: records[i] for i in sorted(used)},
    )
    r.save(T / "trial_data", out)
    return out


def neighbours(out):
    parts = s.database()
    env, osm = s.layers()
    buildings_index = buildings(
        sh.union_all([p[0] for p in parts.values()]).envelope.buffer(0.02)
    )
    roads = env[3]
    pistes = pickle.loads((T / "pistes").read_bytes())
    ids = set().union(*out["near"].values())
    ids.update(
        i
        for a in out["cards"].values()
        if a["status"] == "pass"
        for i, x in a["ring"].items()
        if x["gap_m"] <= 5
    )
    for i in sorted(
        ids
        | {i for a in out["cards"].values() if a["status"] == "pass" for i in a["lots"]}
    ):
        p = out["parcels"][i]
        g = parts[i][0]
        crs = core.local_crs(g)
        local = core.to_metres(g, crs)

        def project(tree):
            return core.to_metres(tree.geometries.take(tree.query(g.buffer(0.04))), crs)

        lines = project(roads)
        b = sh.union_all(project(buildings_index)).intersection(local)
        z, _, coverage, _, digest, mask, _ = lidar.surface(g, masks=True)
        values = z[mask & np.isfinite(z)]
        cut = sh.union_all(lines).intersection(local)
        roles = sorted(
            {
                role
                for a in out["cards"].values()
                if i in a["lots"]
                for role in a["roles"][i]
                if role != "adjoining"
            }
        )
        p.update(
            roles=roles,
            building_m2=b.area,
            road_m=float(sh.distance(local, lines).min()),
            road_inside_m=cut.length,
            piste_m=float(
                sh.distance(local, core.to_metres(pistes.geometries, crs)).min()
            ),
            z_min=float(values.min()) if values.size else None,
            z_max=float(values.max()) if values.size else None,
            coverage=coverage,
            surface=digest,
        )
    # Possible roles by elevation band alone, kept separate from actual route use.
    for k, a in {
        **seeds(),
        **{k: a for k, a in out["cards"].items() if a["status"] == "pass"},
    }.items():
        if a["town"] != "小樽市":
            continue
        ref = a["station"]["reference"]
        lo = ref["runout"][-1][2]
        hi = ref["path"][0][2]
        for i, link in a["ring"].items():
            if link["gap_m"] > 5:
                continue
            p = out["parcels"][i]
            roles = dict(
                upper=p["z_max"] >= hi,
                base=p["z_min"] <= lo,
                return_band=p["z_min"] <= hi and p["z_max"] >= lo,
                road=p["road_m"] == 0,
            )
            p.setdefault("screen", {})[k] = dict(
                **link, roles=[key for key, yes in roles.items() if yes]
            )
    out["neighbours"] = sorted(ids)
    return out


def registry(out):
    import csv

    cards = [
        *seeds().values(),
        *(a for a in out["cards"].values() if a["status"] == "pass"),
    ]
    parts = s.database()
    refs = sorted(
        {
            (a["town"], parts[i][1]["所在"], parts[i][1]["地番"])
            for a in cards
            for i in a["lots"]
        }
    )
    path = Path.home() / "snowrecon_private/r141_registry_request.csv"
    path.parent.mkdir(mode=0o700, exist_ok=True)
    with path.open("x", newline="") as f:
        path.chmod(0o600)
        w = csv.writer(f)
        w.writerow(["市町村", "所在", "地番"])
        w.writerows(refs)
    print("private rows", len(refs))
