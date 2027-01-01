"""Finish Valley, then replay the assigned portion of the frozen Montana queue."""

import json
import os
import subprocess
import sys
from functools import lru_cache
from unittest.mock import patch

import numpy as np
import pyproj
import snowrecon_idwa111 as idaho
from snowrecon_idwa111 import W, data, prev, read, save, scan, sh, transform

D = idaho.D.parent / "queue112"


def valley():
    rows = idaho.queue()[30:]
    assert len(rows) == 12 and all(x["county"] == "Valley" for _, x in rows)
    with patch.object(idaho, "queue", return_value=rows):
        idaho.parcels()
        idaho.valley()


def measure():
    rows = idaho.queue()[30:]
    with patch.object(idaho, "queue", return_value=rows):
        idaho.measure()


PIN = "a2c0d20c4987c0184ab27a429ad84014285fb064"
CHAIN = {83, 84, 85, 87, 88, 89, 90}


@lru_cache(None)
def frozen(name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":docs/snowrecon_us/mtqueue111/" + name + ".json"]
        )
    )


def assigned():
    rows = [
        v
        for v in frozen("queue")
        if v["status"].startswith("queued") and v["rank"] not in CHAIN
    ]
    assert len(rows) == 58 and all(1 <= x["rank"] <= 90 for x in rows)
    return rows


def retry():
    idaho.r.start()
    with patch.object(idaho, "fetch"):
        idaho.valley()


def prepare():
    import shutil

    shutil.copyfile(prev.folder("Valley") / "shapes", W / "shapes")
    for name in ("access", "queue", "native", "measure"):
        fn = "snowrecon_mt" + name + "111.py"
        (W / fn).write_bytes(
            subprocess.check_output(["git", "show", PIN + ":scripts/" + fn])
        )
    prev.pinned()
    for label in ["east", "extra"]:
        frame = frozen(label + "/native")[0]["info"]
        if not (W / (label + ".info")).exists():
            idaho.r.start()
            inv = pyproj.Transformer.from_crs(
                frame["epsg"], 4326, always_xy=True
            ).transform
            area = transform(inv, sh.box(*frame["bounds"]).buffer(-61))
            save(W / "jobs", {label: prev.m.f.n.row(label, area)})
            save(
                W / (label + ".json"),
                [w["url"] for w in frame["windows"] if "window" in w],
            )
            idaho.k.r.c.native()
        actual = prev.grid(W, label)[2]
        folder = W / ("grid-" + label)
        # The window reader expects a group directory and a grid0 array.
        if not (folder / "grid0.npy").exists():
            folder.mkdir(exist_ok=True)
            os.link(W / (label + ".npy"), folder / "grid0.npy")
        save(folder / "native.json", [{"info": actual}])
        print(label, actual["sha256"], flush=True)


def parcels():
    return {k: sh.geometry.shape(v) for k, v in frozen("extra/retained").items()}


def links(ids):
    polys = parcels()
    return {
        k: {
            j: polys[k].boundary.intersection(polys[j].boundary).length
            for j in ids
            if j != k
        }
        for k in ids
    }


def layout(ids):
    flags = frozen("flags") | frozen("addition-flags")
    assert len({flags[i]["block"] for i in ids}) == 1 and flags[ids[0]]["block"]
    assert not any(flags[i]["subdivision"] for i in ids)
    edges = {i: {j for j, m in row.items() if m > 0} for i, row in links(ids).items()}
    assert idaho.connected(ids, edges)
    polys = parcels()
    p = sh.union_all([polys[i] for i in ids])
    assert p.geom_type == "Polygon"
    return transform(scan.edge.ll, p)


def tasks():
    rows = assigned()[:16]
    assert all(set(r["lots"]) <= set(frozen("east/retained")) for r in rows)
    return {str(r["rank"]): r["lots"] for r in rows}


def travel(jobs):
    folder = W / "travel112"
    folder.mkdir(exist_ok=True)
    save(
        folder / "shapes", {k: sh.geometry.mapping(layout(v)) for k, v in jobs.items()}
    )
    with patch.object(prev.m.b, "W", folder):
        prev.m.b.travel()
    return read(folder / "travel")


def trips():
    save(W / "trips", travel(tasks()))


def montana():
    with patch.object(sys, "path", [str(W), *sys.path]):
        import snowrecon_mtmeasure111 as mt
    sw = mt.sweep
    jobs = tasks()
    trips = read(W / "trips")
    if (W / "extensions").exists():
        jobs = read(W / "extensions")
        trips = read(W / "extra_travel")
    for j, (key, ids) in enumerate(jobs.items()):
        if j % int(os.getenv("IDWA_WORKERS", "1")) != int(os.getenv("IDWA_INDEX", "0")):
            continue
        path = W / (key + ".result")
        if path.exists():
            continue
        label = "extra" if key.startswith("plus") else "east"
        info = read(W / (label + ".info"))
        digest = frozen(label + "/native")[0]["info"]["sha256"]
        if (
            info["sha256"] != digest
            or info["bounds"] != frozen(label + "/native")[0]["info"]["bounds"]
            or info["epsg"] != 32611
        ):
            save(
                path,
                {
                    "status": "hash-mismatch",
                    "expected": digest,
                    "actual": info["sha256"],
                },
            )
            continue
        geo = layout(ids)
        flags = idaho.r.checkmap(geo)
        assert not any(flags.values())
        fit = scan.gate.site_fit(geo)
        assert fit["status"] == "qualified"
        job = prev.m.f.n.row(key, geo)
        with patch.multiple(mt, W=W, D=W):
            win = mt.window("grid-" + label, key, job)
        z, t = win[:2]
        with patch.object(sw, "W", W):
            sweep = prev.sweep(sw, key, geo, fit, trips[key], z, t)
        terrain = mt.terrain(win, sweep)
        routes = route(mt, win, sweep)
        print(key, terrain, flush=True)
        save(
            path,
            {
                "status": "done",
                "grid": label,
                "grid_sha256": digest,
                "operating": flags,
                "sweep": sweep,
                "terrain": terrain,
                "routes": routes,
            },
        )


def route(mt, win, sweep):
    import snowrecon_exposure as ex

    raw, base, job, p, inv = win
    z, t = mt.loop.smaller(raw, base)
    project = mt.f.n.w.projector(job["lon"])[0]
    mask = mt.sweep.geometry_mask([p], z.shape, t, invert=True)
    slope = mt.sweep.base_angle(z)
    _, steep = mt.rt.terrain.steep_runs(z, mask & (slope > 35), 3)
    pick = sweep["best"] or sweep["longest"]
    tip, foot = [
        int(np.ravel_multi_index(mt.loop.rowcol(t, *project(*pick[i])), z.shape))
        for i in ("head", "bottom")
    ]
    edges = mt.rt.links(z, mask & ~steep, p, t)
    paths = mt.loop.linework(z, t, p, inv, edges, tip, foot)
    assert paths["descent"]["vertical_m"] == pick["drop_m"]
    clear = {k: bool(mt.f.n.clear(v, steep, t, p, project)) for k, v in paths.items()}
    line = transform(project, sh.LineString(paths["descent"]["polyline"]))
    private = mt.sweep.geometry_mask([p], raw.shape, base, invert=True)
    exposure = ex.exposure(raw, base, private, line)
    easement = sh.geometry.shape(frozen("title")["MT"]["geometry"])
    overlay = intersections(p, paths, easement, project)
    return {"paths": paths, "clear": clear, "exposure": exposure, "overlay": overlay}


def intersections(p, paths, easement, project):
    return {
        "area_m2": p.intersection(transform(project, easement)).area,
        "route_m": {
            k: transform(
                project, sh.LineString(v["polyline"]).intersection(easement)
            ).length
            for k, v in paths.items()
        },
        "scope": "MT intersection published in #701 only. Other encumbrances and terms unresolved.",
    }


def extensions():
    from itertools import combinations

    block = parcels()
    edges = links(list(block))
    prior = {
        frozenset(x["lots"]): str(x["rank"])
        for x in frozen("queue")
        if x["rank"] <= 90 and x["status"] == "measured"
    }
    prior.update(
        {
            frozenset(v["lots"]): "extension " + k
            for k, v in frozen("extra/fits").items()
            if v["status"] == "eligible"
        }
    )
    prior.update({frozenset(v): k for k, v in tasks().items()})
    known = frozen("flags") | frozen("addition-flags")
    for contacts in frozen("neighbours").values():
        for i, v in contacts.items():
            if i in block and v.get("block"):
                known.setdefault(i, {"block": v["block"]})
    high = frozen("extra/fits")["105"]["added"]
    checks = {}
    options = []
    for key, ids in tasks().items():
        result = read(W / (key + ".result"))
        if not result.get("terrain", {}).get("trigger"):
            continue
        others = [
            i
            for i in block
            if i not in ids and known[i]["block"] == known[ids[0]]["block"]
        ]
        checks[key] = []
        for n in range(1, 6 - len(ids)):
            for added in combinations(others, n):
                lots = ids + list(added)
                if not idaho.connected(
                    lots, {i: {j for j, m in edges[i].items() if m > 0} for i in lots}
                ):
                    continue
                p = sh.union_all([block[i] for i in lots])
                if p.geom_type != "Polygon":
                    continue
                fit = scan.gate.site_fit(transform(scan.edge.ll, p))
                ref = prior.get(frozenset(lots))
                row = {
                    "added": added,
                    "fit": fit,
                    "reference": ref,
                    "status": "compared" if ref else "queued · native replay cap",
                }
                if fit["status"] != "qualified":
                    row["status"] = fit["status"]
                elif (
                    not ref
                    and added == (high,)
                    and not set(lots) - set(frozen("control")["lots"])
                ):
                    options.append((len(lots), key, lots))
                checks[key].append(row)
    # Prefer the fewest lots including the known high point, with full direct checks.
    jobs = {"plus" + key: lots for _, key, lots in sorted(options)[:2]}
    for key, rows in checks.items():
        for row in rows:
            for name, lots in jobs.items():
                if set(lots) == set(tasks()[key] + list(row["added"])):
                    row.update(status="compared", reference=name)
    save(W / "blocks", checks)
    save(W / "extensions", jobs)
    save(W / "extra_travel", travel(jobs) if jobs else {})
    print(list(jobs))


def finish_valley():
    root = prev.folder("Valley")
    source = data("idwa111/queue")
    rows = {}
    grid = read(root / "Valley.info")
    assert grid["sha256"] == data("idwa111/audit")["grids"]["Valley"]["info"]["sha256"]
    for n, (_, x) in enumerate(idaho.queue()[30:], 1):
        key = f"q{30 + n}"
        old = source[key]
        assert old["status"] == "pending"
        result = read(root / f"q{n:02}.result")
        sweep = result["sweep"]
        assert sweep["lots"] == x["ids"]
        sweep["lots"] = old["lots"]
        result["overlaps"] = {
            label: result["overlaps"][i] for label, i in zip(old["lots"], x["ids"])
        }
        rows[key] = dict(
            result,
            grid_sha256=grid["sha256"],
            status="done",
            before=old["return_m"],
            after=idaho.figures(result),
            records=old["records"],
            trigger=idaho.trigger(result["measurement"]),
        )
    save(D / "valley.json", rows)


def evidence():
    meters = {}
    grids = {}
    for suffix, names in [
        ("", ["east", "extra"]),
        ("Valley", ["Valley"]),
        ("mt", ["mt"]),
        ("retry", []),
    ]:
        root = prev.folder(suffix)
        if suffix == "retry" and not (root / "catalog").exists():
            continue
        logs = list(map(int, (root / "disk").read_text().split()))
        meters[suffix or "Montana"] = {
            "bytes": int((root / "bytes").read_text()),
            "requests_sampled": len(logs),
            "minimum": min(logs),
        }
        for name in names:
            info = read(root / (name + ".info"))
            checks = read(root / (name + ".identity"))
            grids[name] = {"info": info, "identity": checks}
    assert read(W / "controls.json") == data("idwa110/controls")
    assert (
        sum(x["bytes"] for x in meters.values()) < 2**30
        and min(x["minimum"] for x in meters.values()) >= 6 * 2**30
    )
    save(
        D / "audit.json",
        {
            "inventory": PIN,
            "stop": prev.PIN,
            "grids": grids,
            "meters": meters,
            "controls": "Identical to idwa110/controls.json",
            "catalog": [
                read(prev.folder(x) / "catalog")
                for x in ("Valley", "retry")
                if x in meters
            ],
            "maps": read(prev.folder("Valley") / "pins"),
        },
    )


def approach(ids, result):
    """Apply shared approach evidence only after verifying the same endpoint."""
    pick = result["sweep"]["best"]
    ref = frozen("stop-105")["best"]
    assert pick["bottom"] == ref["bottom"]
    project = prev.m.f.n.w.projector(pick["bottom"][0])[0]
    polygon = transform(project, layout(ids))
    connector = transform(project, sh.LineString(frozen("site")["connector"]))
    assert abs(connector.length - pick["road_m"]) < 1e-5
    assert connector.difference(polygon).length == 0
    zone = sh.geometry.shape(frozen("title")["MT"]["geometry"])
    assert not connector.intersects(transform(project, zone))
    return {
        "outside_m": 0,
        "easement_m": 0,
        "rights": "unresolved",
        "winter": "unresolved",
        "route": "../mtqueue111/roads.json",
        "direct_source": "../mtqueue111/control.json",
        "sale": "unresolved",
        "terms": "unresolved",
        "affiliation": "unresolved",
    }


def publish():
    from collections import defaultdict

    labels = defaultdict(lambda: f"M{len(labels) + 1:02}")
    rows = []
    results = {}
    blocks = read(W / "blocks")
    extra = read(W / "extensions")
    flags = frozen("flags") | frozen("addition-flags")
    cuts = frozen("east/upper-boundary") | frozen("extra/upper-boundary")
    direct = frozen("control")["lots"]
    for x in assigned():
        ids = x["lots"]
        prior = [
            {
                k: v.get(k)
                for k in (
                    "return_m",
                    "vertical_m",
                    "relief_m",
                    "parcel_m",
                    "days",
                    "source",
                )
            }
            for v in x["prior"]
        ]
        key = str(x["rank"])
        row = {
            "rank": x["rank"],
            "priority": x["priority"],
            "lots": [labels[i] for i in ids],
            "prior": prior,
        }
        if key in tasks():
            result = read(W / (key + ".result"))
            row["status"] = result["status"]
            if row["status"] == "done":
                results[key] = result
            else:
                row.update(result)
        else:
            row.update(
                status="queued",
                reason="30 native replays including Valley and two same-block additions",
            )
        rows.append(row)
    for key, ids in {**tasks(), **extra}.items():
        if key in extra:
            results[key] = read(W / (key + ".result"))
            if results[key].get("sweep", {}).get("best"):
                results[key]["approach"] = approach(ids, results[key])
        if key not in results:
            continue
        v = results[key]
        v["sweep"]["lots"] = [labels[i] for i in ids]
        v["contacts"] = {
            labels[i]: {labels[j]: m for j, m in row.items()}
            for i, row in links(ids).items()
        }
        v["records"] = {
            labels[i]: dict(flags[i], direct=direct.get(i), boundary=cuts[i])
            for i in ids
        }
    for rank, choices in blocks.items():
        for row in choices:
            row["added"] = [labels[i] for i in row["added"]]
            ref = row["reference"]
            if ref:
                evidence = (
                    results[ref]
                    if ref in results
                    else frozen("stop-" + ref.split()[-1])
                )
                after = evidence["terrain"]
                row["measured"] = {
                    k: after[k] for k in ("return_m", "road_m", "vertical_m", "days")
                }
                row["best_retained_m"] = max(
                    after["return_m"], results[rank]["terrain"]["return_m"]
                )
    save(D / "montana.json", rows)
    save(D / "stops.json", results)
    save(D / "blocks.json", blocks)


if __name__ == "__mp_main__":
    idaho.k.r.c.a.e.guard = idaho.k.r.guard
    idaho.k.r.c.a.e.WORK = W
if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()
