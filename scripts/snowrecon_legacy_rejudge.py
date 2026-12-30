"""Run 128. Local MOJ archive reconciliation for historical assembly screens."""

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import shapely as sh
import snowrecon_g02_22_search as old
import snowrecon_sweetgrass_niseko as prior
import snowrecon_verified_fringe as base
import snowrecon_yubari_ring as whole
from snowrecon_verified_fringe import (
    ROOT,
    b,
    bst,
    c,
    core,
    inputs,
    lidar,
    mid,
    native,
    require,
    ring,
    view,
)

TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr128"))
BELT = list(b.read(inputs.SWEETGRASS_NISEKO)["census"])
NORTH = ["幌加内町", "羽幌町", "中頓別町"]


def space():
    require(
        shutil.disk_usage("/").free > 3 * 1024**3
        and sum(p.stat().st_size for p in TMP.rglob("*") if p.is_file())
        < 1536 * 1024**2,
        "disk limit",
    )


def inventory():
    names = BELT + NORTH
    codes = {
        v["N03_004"]: v["N03_007"]
        for ft in b.scan.boundaries()
        for v in [ft["properties"]]
        if v["N03_004"] in names
    }
    codes["幌加内町"] = "01439"  # MOJ retains the pre-transfer code, as in bst.windows.
    with patch.object(base, "TOWNS", codes):
        pins = base.verify()
    return {
        name: dict(code=code, **pins.get(code, dict(match=False)))
        for name, code in codes.items()
    }


def stage(job):
    name, p = job
    space()
    if not p["match"]:
        return
    path = base.CACHE / p["filename"]
    # Re-stage only from the freshly verified archive.
    (TMP / (path.stem + ".lots")).unlink(missing_ok=True)
    with (
        native.guarded(),
        patch.object(view, "space", space),
        patch.object(prior.ski, "priority", lambda r: r["town"]),
    ):
        prior.ski.prepare(TMP, {name: path}, {name: dict(town=name)})
    space()


def setup():
    TMP.mkdir(exist_ok=True)
    space()
    with native.guarded():
        pins = inventory()
    print({n: (p["code"], p["match"]) for n, p in pins.items()}, flush=True)
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(stage, pins.items()))
    return pins


def layers(pins):
    with patch.object(base, "TOWNS", pins):
        return base.layers()


def parts(pin):
    return list(prior.ski.read_lots(TMP, base.CACHE / pin["filename"]))


def subset(lots, w):
    area, bound = w[2:4]
    sh.prepare(area)
    sh.prepare(bound)
    return [r for r in lots if area.intersects(r[0]) and bound.covers(r[0])]


def reconstruct(name, pin, env, cap):
    """Repeat the historical inventory generators. Join by normalized WKB only."""
    import snowrecon_niseko_g02_22 as nis

    idx, pistes, trees, _ = env
    public = trees["kokuyu"]
    allparts = parts(pin)
    result = {}

    def add(lots, ids, geom=None, upper=()):
        keys = [c.digest(lots[i][0]) for i in ids]
        g = sh.union_all([lots[i][0] for i in ids])
        saved = geom if geom is not None else g
        result[c.digest(saved)] = dict(
            lots=keys, upper=[c.digest(lots[i][0]) for i in upper]
        )
        if geom is not None and not g.equals(saved):
            result[c.digest(saved)]["clip_iou"] = base.agreement(g, saved)

    def trims(lots, ids, g, n):
        metrics, info = c.measure(g, cap, graded=True)
        if not metrics or not metrics.get("return_msr"):
            return
        chain = c.trims(
            [lots[i][0] for i in ids], idx[-1], c.corridor(g, info), core.local_crs(g)
        )
        from itertools import islice

        for subset_ids in islice(chain, n):
            add(lots, [ids[i] for i in subset_ids])

    spec = next(
        (
            g["towns"][name]
            for g in b.read(inputs.CURRENT_SEARCH)["groups"].values()
            if name in g["towns"]
        ),
        None,
    )
    if name == "蘭越町":
        w = nis.window(name, b.read(inputs.NISEKO_SEARCH)["towns"][name])
    elif spec:
        w = next(old.windows({name: spec}))
    else:
        w = None
    if w and name not in ("小樽市", "赤井川村", "倶知安町"):
        lots = subset(allparts, w)
        _, _, studies, paths = old.pipeline.current_inventory(
            name, lots, idx, public, pistes
        )
        for ids in paths:
            add(lots, ids)
        parents = {
            r["outline"]
            for r in (spec or b.read(inputs.NISEKO_SEARCH)["towns"][name])["trials"]
            if r.get("gate") == "corridor"
        }
        parents.update(
            x.get("parent")
            for x in b.read(inputs.RANKOSHI_RESUME)["groups"]["belt-limits"]["rows"]
            if x["town"] == name
        )
        for _, ids, g, *_ in studies:
            add(lots, ids)
            if c.digest(g) in parents:
                trims(lots, ids, g, 110)
    if name in ("赤井川村", "留寿都村", "仁木町"):
        w = next(c.windows([name]))
        lots = subset(allparts, w)
        keys = {c.digest(x[0]): x for x in allparts}
        seeds = {
            k: [[keys[v] for v in r[f]] for f in ("base", "ski")]
            for k, r in b.read(inputs.SEEDS)[name].items()
        }
        _, studies, _ = c.inventory(lots, idx, public, pistes)
        for _, ids, g, *_ in c.search_area(
            lots, studies, idx[-1], c.neighbourhood(name, seeds)
        ):
            add(lots, ids, g)
            if any(
                r.get("trim") and r["outline"] == c.digest(g)
                for r in b.read(inputs.COMPONENTS)["towns"][name]["rows"]
            ):
                trims(lots, ids, g, 1)
    print(name, len(result), "historical outlines", flush=True)
    return result


def pipeline(pins, env):
    # Run 80 exported aggregate stops only. Rebuild both populations and
    # check those denominators before associating any individual measurements.
    idx, pistes, trees, _ = env
    source = b.read(inputs.PIPELINE)["towns"]
    out = []
    for w in bst.windows(bst.PROVEN, resumed=True):
        name = w[0]
        if name not in BELT or not source[name]["components"]["seeds"]:
            continue
        lots = subset(parts(pins[name]), w)
        expected = source[name]
        require(len(lots) == expected["bst"]["parcels"], "Run 80 window")
        rows, seeds = c.resumed_studies(name, lots, idx, trees["kokuyu"])
        print(name, len(rows), len(seeds), flush=True)
        require(len(seeds) == expected["components"]["seeds"], "Run 80 seeds")
        for key, (lower, upper) in seeds.items():
            out.append(
                dict(
                    town=name,
                    stage="bst",
                    lots=[c.digest(p[0]) for p in lower + upper],
                    upper=[c.digest(p[0]) for p in upper],
                )
            )
        _, studies, _ = c.inventory(rows, idx, trees["kokuyu"], pistes)
        studies = c.search_area(rows, studies, idx[-1], c.neighbourhood(name, seeds))
        require(len(studies) == expected["components"]["study"], "Run 80 components")
        for _, ids, g, *_ in studies:
            gs = [rows[i][0] for i in ids]
            out.append(
                dict(
                    town=name,
                    stage="component",
                    lots=[c.digest(z) for z in gs],
                    outline=c.digest(g),
                    clip_iou=base.agreement(sh.union_all(gs), g),
                )
            )
    return out


def north_candidates(name, pin, env, cache):
    """Backup survey of road-reachable whole lots in current pass meshes."""
    cells = base.cells(name)
    codes = sorted(cells, key=lambda k: (-cells[k]["margin"], k))
    tree = sh.STRtree([b.cell(k) for k in codes])
    rows = []
    for g, ref, h in parts(pin):
        ids = tree.query(g, predicate="intersects")
        if not len(ids):
            continue
        area = core.to_metres(g, core.local_crs(g)).area
        r = dict(
            town=name,
            stage="northern_single",
            lots=[c.digest(g)],
            cell=codes[min(ids)],
            area=area,
        )
        r["margin"] = cells[r["cell"]]["margin"]
        rows.append(r)
        if area < 30000:
            r.update(status="area", short_m2=30000 - area)
        elif (dist := ring.distance(g, (env[3],))) is None or dist > 1100:
            r.update(
                status="road_search_empty" if dist is None else "road", road_m=dist
            )
        else:
            r["road_m"] = dist
            rec = whole.describe(g, env)
            r["overlaps"] = rec["overlaps"]
            r["review"] = rec["review"]
            if rec["blocks"]:
                r.update(status="blocked", blocks=rec["blocks"])
                continue
            with patch.object(b.scan, "mosaic", cache.stitch):
                z, _ = c.coarse(g)
            r["coarse"] = z
            if z is None:
                r["status"] = "coarse_void"
            elif z < 140:
                r.update(status="coarse_relief", short_m=150 - z)
            else:
                r["keys"] = view.keys(g)
    print(name, len(rows), Counter(r.get("status", "native") for r in rows), flush=True)
    return rows


SOURCES = {
    136: (inputs.BATCH, "4e4504c402aa767073dddc305f369b2f1b83ff02"),
    138: (inputs.COMPONENTS, "ed8ccb6b75d896c7c5cdad46b4aa9175a19ecc87"),
    143: (inputs.PIPELINE, "7277d07dae4cec93f6a4aed81c159a105bf8b900"),
    174: (inputs.CURRENT_SEARCH, "7c53cb6de26b101848cb2f0e77d04e26853198a0"),
    223: (inputs.RANKOSHI_RESUME, "487d6d9f1a8a643036126ec0c6e32f7883e89347"),
    228: (inputs.RANKOSHI_FINISH, "755f0af8ddfa13ffcd87ac34561bf6980d36fd12"),
}
REPORT = "docs/snowrecon_legacy_rejudge.json"


@lru_cache(None)
def coverage(town):
    # These are geographic cross-references, not claims of identical parcel coverage.
    for path in (inputs.VERIFIED_FRINGE, inputs.FURANO_VERIFIED_CARDS):
        if town in b.read(path)["towns"]:
            return path
    if town == "札幌市":
        return inputs.SAPPORO_VERIFIED
    require(town in ("洞爺湖町", "壮瞥町"), "missing coverage reference")
    return inputs.WHOLELOT


def ledger(pipe, excluded=None):
    seeds = b.read(inputs.SEEDS)
    out = []

    def add(pr, n, path, x):
        if n not in BELT:
            if excluded is not None:
                excluded.append(dict(pr=pr, town=n, path=path, stage=x.get("stage","study"),
                                     live=x.get("gate"), status="out_of_scope", covered_by=coverage(n)))
            return
        r = dict(
            pr=pr,
            town=n,
            path=path,
            stage=x.get("stage", "study"),
            live=x.get("gate", "aggregate_only"),
        )
        for k in (
            "lots",
            "upper",
            "outline",
            "clip_iou",
            "base_cell",
            "road_m",
            "median",
            "p25",
            "steep",
            "relief_1a",
            "graded_3m",
            "graded_5m",
            "coverage_ratio",
            "dem1a_sha256",
            "floor",
            "msr",
            "graded",
        ):
            if k in x and (k != "lots" or isinstance(x[k], list)):
                r[k] = x[k]
        if "coverage" in x:
            r["coverage_ratio"] = x["coverage"]
        if "dem1a" in x:
            r["dem1a_sha256"] = x["dem1a"]
        if r["stage"] == "survey":
            r["status"] = "mesh_survey_only"
        elif r["live"] == "limit":
            r["status"] = "unmeasured_limit"
        elif r.get("coverage_ratio", 1) != 1 or r["live"] == "coverage":
            r["status"] = "partial_coverage"
        out.append(r)

    for name, group in seeds.items():
        for key, v in group.items():
            add(
                136,
                name,
                "belt_resume/" + key,
                dict(v, stage="bst", lots=v["base"] + v["ski"], upper=v["ski"]),
            )
    for name, t in b.read(inputs.COMPONENTS)["towns"].items():
        for i, x in enumerate(t["rows"]):
            add(138, name, str(i), x)
            if "trim" in x:
                add(138, name, str(i) + "/trim", dict(x["trim"], stage="trim"))
    for i, x in enumerate(pipe):
        add(143, x["town"], str(i), x)
    for group, g in b.read(inputs.CURRENT_SEARCH)["groups"].items():
        for name, t in g["towns"].items():
            for i, x in enumerate(t["trials"]):
                if x["stage"].startswith("akaigawa_"):
                    seed = seeds[name][x["stage"].split("_")[-1]]
                    x.update(lots=seed["base"] + seed["ski"], upper=seed["ski"])
                add(174, name, group + "/" + str(i), x)
    for pr in (223, 228):
        for key, g in b.read(SOURCES[pr][0])["groups"].items():
            for i, x in enumerate(g["rows"]):
                add(pr, x["town"], key + "/" + str(i), x)
    return out


@lru_cache(None)
def previous_rows():
    d = b.read(inputs.SWEETGRASS_NISEKO)
    ids = {x.get(k) for x in d["rows"] for k in ("id", "outline")} - {None}
    groups = {tuple(sorted(x["lots"])) for x in d["rows"] if x.get("lots")}
    geoms = {k: sh.geometry.shape(v["geometry"]) for k, v in d["parcels"].items()}
    for group in groups:
        if set(group) <= geoms.keys():
            ids.add(c.digest(sh.union_all([geoms[k] for k in group])))
    return ids, groups


def join(rows, lookups):
    ids, groups = previous_rows()
    for r in rows:
        if "status" in r:
            continue
        key = r.get("outline")
        if key in ids:
            r["status"] = "run121_id"
            continue
        if not r.get("lots"):
            r.update(lookups.get(r["town"], {}).get(key, {}))
        if not r.get("lots"):
            r["status"] = "fingerprint_unresolved"
        elif tuple(sorted(r["lots"])) in groups:
            r["status"] = "run121_lots"
        elif r.get("clip_iou", 1) < 0.95:
            r["status"] = "clipped_below_95pct"
        elif len(r["lots"]) > 5:
            r["status"] = "over_five_lots"


def measure(r, table, env, cap):
    """Measure a whole assembly and retain the lower station even for return stops."""
    import numpy as np

    upper = set(r.get("upper", []))
    parts = [table[k] for k in r["lots"]]
    g = sh.union_all([v[0] for v in parts])
    low = sh.union_all([table[k][0] for k in r["lots"] if k not in upper])
    r.update(
        geometry_hash=c.digest(g),
        area=core.to_metres(g, core.local_crs(g)).area,
        keys=view.keys(g),
    )
    cap.acquire(r["keys"])
    missing = sorted(set(r["keys"]) - cap.verified.keys())
    if missing:
        r.update(missing=missing, status="dem1a_pending")
        return
    ev = {}
    verify = lidar.verify

    def save(*args, **kw):
        result = verify(*args, **kw)
        ev.update(kw["evidence"])
        return result

    with patch.object(lidar, "verify", save):
        m = base.measure(
            (g, low, {k: (str(cap.paths[k]), cap.verified[k]) for k in r["keys"]})
        )
    if not m.get("coverage_ratio") == 1 or "median" not in m:
        r.update(status="partial_coverage", metrics=m)
        return
    if "low" not in m and ev["grade_mask"].any():
        y, x = np.unravel_index(
            np.where(ev["grade_mask"], ev["grid"], np.inf).argmin(), ev["grid"].shape
        )
        m["low"] = list(
            core.transformer(core.local_crs(g), 4326)(*(ev["dst"] * (x + 0.5, y + 0.5)))
        )
    if "low" in m:
        distance, _ = b.access(m["low"], env[3])
        m["road_m"] = distance if np.isfinite(distance) else None
        m["snow"] = {
            src: b.floor(
                r["town"],
                m["low"],
                region="North44" if r["town"] in NORTH else "Shiribeshi",
                version="v1",
                source=src,
            )
            for src in ("G02-12", "G02-22")
        }
    m.update(town=r["town"], needs=[])
    if "gate" not in m:
        floor = b.floor

        def regional(name, point, **opts):
            if opts["version"] != "v1":
                return "fail"
            return floor(
                name,
                point,
                region="North44" if name in NORTH else "Shiribeshi",
                version="v1",
                source=opts["source"],
            )

        with (
            patch.object(b, "floor", regional),
            patch.object(lidar, "load", cap.load),
            patch.object(lidar, "prefetch", lambda g: None),
        ):
            m["gate"] = whole.decide(m, g, env, cap)
        if not r["registry"] and "verify-doyu" in m["needs"]:
            m["needs"].remove("verify-doyu")
        if upper and m["gate"] == "eligible":
            m["needs"].append("allow_skithrough")
    m["steep_result"] = m.get(
        "avoidance",
        dict(
            verdict="below_sustained"
            if m["steep"] < lidar.STEEP_LIMIT
            else "avoidance_unproven",
            paths={},
        ),
    )
    m["shortfalls"] = whole.shortfalls(m)
    r.update(metrics=m, status=m["gate"])


def check_lots(keys, table, source):
    if not set(keys) <= table.keys():
        return "fingerprint_unresolved"
    row = dict(
        parcel_count=len(keys),
        parcels=[table[k][1] for k in keys],
        parcel_geometries=[sh.geometry.mapping(table[k][0]) for k in keys],
    )
    found, errors = base.audit.match(row, source)
    return "ok" if len(found) == len(keys) and not errors else "audit_failed"


def evaluate(name, rows, pin, env, cap, doc):
    lots = parts(pin)
    source = {base.audit.key(ref): g for g, ref, _ in lots}
    table = {c.digest(p[0]): p for p in lots}
    registry = any(
        m["name"] == name
        for d in b.read(inputs.DOYU_TABLE)["districts"].values()
        for m in d["municipalities"]
    )
    seen = previous_rows()[0]

    def test(r):
        keys = r["lots"]
        r["audit"] = check_lots(keys, table, source)
        if r["audit"] != "ok":
            r["status"] = r["audit"]
            return
        if "status" in r:
            return
        g = sh.union_all([table[k][0] for k in keys])
        if c.digest(g) in seen:
            r["status"] = "run121_geometry"
            return
        r.update(registry=registry, review=[], blocks=[])
        for k in keys:
            if k not in doc["lots"]:
                geom, ref, h = table[k]
                doc["lots"][k] = dict(
                    whole.describe(geom, env),
                    geometry=sh.geometry.mapping(geom),
                    ref=ref,
                )
            rec = doc["lots"][k]
            if rec["review"]:
                r["review"].append(k)
            if set(rec["blocks"]) - ({"hoan"} if k in r.get("upper", []) else set()):
                r["blocks"].append(k)
        measure(r, table, env, cap)
        if r["blocks"]:
            r["status"] = "blocked"
        elif r["review"] and r["status"] == "eligible":
            r["status"] = "sliver_review"

    for r in rows:
        test(r)
    print(name, Counter(x.get("status") for x in rows), flush=True)


def promising(r):
    m = r.get("metrics", {})
    if r.get("review"):
        return True
    if "median" not in m:
        return False
    if m.get("mode"):
        return True
    for mode in ("natural", "graded"):
        values = mid.hb.terrain(dict(m, return_mode=mode))
        if all(v is not None for v, _ in values.values()):
            gaps = [cut - v for v, cut in values.values() if v < cut]
            if len(gaps) == 1 and gaps[0] <= 10:
                return True
    return False


def expand(name, rows, pin, env, cap, cache, doc):
    seeds = [r for r in rows if promising(r)]
    if not seeds:
        return []
    lots = parts(pin)
    table = {c.digest(p[0]): p for p in lots}
    idx = sh.STRtree([p[0] for p in lots])
    source = {base.audit.key(ref): g for g, ref, _ in lots}
    records = doc["lots"]

    def describe(k):
        g, ref, _ = table[k]
        if k not in records:
            records[k] = dict(
                whole.describe(g, env), geometry=sh.geometry.mapping(g), ref=ref
            )
        v = records[k]
        if "profile" not in v:
            v["profile"] = whole.profile(g, cache)
            v["road_m"] = ring.distance(g, (env[3],))
            if "high" in v["profile"]:
                v["relief"] = v["profile"]["high"] - v["profile"]["low"]
        return v

    @lru_cache(None)
    def neighbours(k):
        g = table[k][0]
        describe(k)
        links = base.graph_for(g, idx, lots, env[0][-1])
        adj = {c.digest(lots[i][0]): edge for i, edge in links.items()}
        for key in adj:
            describe(key)
        doc["adjacent"][k] = adj
        return adj

    children = []
    seen = {tuple(sorted(r["lots"])) for r in rows}
    for seed in seeds:
        seed["seed"] = True
        queue = [seed]
        for r in queue:
            group = r["lots"]
            near = sorted(set().union(*(neighbours(k) for k in group)) - set(group))
            if len(group) >= 5:
                continue
            use = [k for k in near if not set(records[k]["blocks"]) - {"hoan"}]

            def level(k, field):
                return records[k]["profile"].get(field)

            options = defaultdict(list)
            for field, role, func in [
                ("high", "upper", max),
                ("low", "base", min),
                ("gentle", "return", max),
                ("road", "road", min),
            ]:

                def value(k):
                    return records[k]["road_m"] if field == "road" else level(k, field)

                eligible = [
                    k
                    for k in use
                    if value(k) is not None
                    and (role == "upper" or not records[k]["blocks"])
                ]
                if not eligible:
                    continue
                best = func(eligible, key=value)
                before = [value(k) for k in group if value(k) is not None]
                if (
                    not before
                    or func(before + [value(best)]) != func(before)
                    or (role == "return" and value(best) > 0)
                ):
                    options[best].append(role)
            for k, roles in options.items():
                new = tuple(sorted(group + [k]))
                if new in seen:
                    continue
                seen.add(new)
                upper = r.get("upper", []) + (
                    [k] if "hoan" in records[k]["blocks"] else []
                )
                child = dict(
                    town=name,
                    stage="extension",
                    parent=r["geometry_hash"],
                    seed_hash=seed["geometry_hash"],
                    lots=list(new),
                    added=k,
                    roles=roles,
                    upper=upper,
                    registry=seed["registry"],
                    live="unmeasured",
                    review=[v for v in new if records[v]["review"]],
                    blocks=r["blocks"],
                )
                child["audit"] = check_lots(new, table, source)
                children.append(child)
                if child["audit"] != "ok":
                    child["status"] = child["audit"]
                    continue
                measure(child, table, env, cap)
                if child["blocks"]:
                    child["status"] = "blocked"
                elif child["review"] and child["status"] == "eligible":
                    child["status"] = "sliver_review"
                if len(new) < 5 or promising(child):
                    queue.append(child)
    print(name, len(seeds), "seeds", Counter(x["status"] for x in children), flush=True)
    return children


def northern_sets(name, pin, env, cache, rows):
    """Enumerate two and three lots, including boundary reviews, from >=1 ha anchors."""
    if not rows:
        return []
    table = {c.digest(p[0]): p for p in parts(pin)}
    records = {r["lots"][0]: r for r in rows}
    keys = list(records)
    gs = [table[k][0] for k in keys]
    idx = sh.STRtree(gs)
    anchors = [
        g
        for k, g in zip(keys, gs)
        if records[k]["area"] >= 10000 and not records[k].get("blocks")
    ]
    wanted = set()
    for _ in range(2):
        new = (
            set(
                i
                for g in anchors
                for i in idx.query(g, predicate="dwithin", distance=0.0005)
            )
            - wanted
        )
        wanted.update(new)
        anchors = [gs[i] for i in new]
    eligible = {}
    for i in sorted(wanted):
        k, g = keys[i], gs[i]
        r = records[k]
        if r.get("blocks"):
            continue
        if "overlaps" not in r:
            rec = whole.describe(g, env)
            r.update(overlaps=rec["overlaps"], review=rec["review"])
            if rec["blocks"]:
                r["blocks"] = rec["blocks"]
                continue
        eligible[k] = g
    graph = whole.fu.graph(eligible, eligible, env[0][-1])
    result = []
    for group in whole.candidates(records, graph):
        if len(group) < 2:
            continue
        g = sh.union_all([eligible[k] for k in group])
        area = core.to_metres(g, core.local_crs(g)).area
        distance = ring.distance(g, (env[3],))
        r = dict(
            town=name,
            stage="northern_set",
            lots=list(group),
            area=area,
            road_m=distance,
            margin=max(records[k]["margin"] for k in group),
            review=[k for k in group if records[k].get("review")],
        )
        result.append(r)
        if area < 30000:
            r.update(status="area", short_m2=30000 - area)
        elif distance is None or distance > 1100:
            r["status"] = "road_search_empty" if distance is None else "road"
        else:
            with patch.object(b.scan, "mosaic", cache.stitch):
                z, _ = c.coarse(g)
            r["coarse"] = z
            if z is None:
                r["status"] = "coarse_void"
            elif z < 140:
                r.update(status="coarse_relief", short_m=150 - z)
            else:
                r["keys"] = view.keys(g)
    print(
        name,
        "connected",
        Counter(r.get("status", "native") for r in result),
        flush=True,
    )
    return result


PIN354 = "9206978a9c2365a1ab8cf4e3e53418f6bcf42104"


def published():
    """Known footprint and variant identities, including the pending coast survey."""
    path = "docs/snowrecon_niseko_coast.json"
    raw = subprocess.check_output(
        ["git", "--no-lazy-fetch", "show", PIN354 + ":" + path], cwd=ROOT
    )
    require(
        hashlib.sha256(raw).hexdigest()
        == "68eda7a0f3e54bb9b2125d72f4805277265090a8ed582d26f1382dbb2741c9a2",
        "coast pin",
    )
    hashes = set()

    def walk(o):
        if isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, dict):
            if o.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in o:
                hashes.add(c.digest(sh.geometry.shape(o)))
            else:
                for k, v in o.items():
                    if k in ("outline", "fingerprint", "id", "hash") and isinstance(
                        v, str
                    ):
                        hashes.add(v)
                    elif k == "sites" and isinstance(v, list):
                        hashes.update(x for x in v if isinstance(x, str))
                    else:
                        walk(v)

    walk(json.loads(raw))
    for path in (
        *ring.EXCLUDE,
        inputs.SWEETGRASS_NISEKO,
        inputs.VERIFIED_FRINGE,
        inputs.FURANO_VERIFIED_CARDS,
        inputs.SAPPORO_VERIFIED,
        inputs.HB035_TOMAMU,
        inputs.YUBARI_RING_CARDS,
        inputs.DISCRETION_SWEEP,
    ):
        walk(b.read(path))
    return hashes


def run(limit):
    pins = setup()
    require(all(p["match"] for p in pins.values()), "archive pin drift")
    cache = whole.Terrain(TMP)
    base.space = space
    base.TMP = TMP
    cap = mid.Budget(TMP, limit)
    doc = dict(
        archives=pins,
        lots={},
        adjacent={},
        northern={},
        extensions=[],
        rules=whole.RULES,
        prior_coast=PIN354,
    )
    with (
        native.guarded(),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
        patch.object(view, "space", space),
        patch.object(b.scan, "mosaic", cache.stitch),
    ):
        doc["preflight"] = base.preflight(cap)
        if not doc["preflight"]:
            cap.cap = 0
        env = layers(pins)
        with patch.object(lidar, "load", cap.load):
            lookup = {
                n: reconstruct(n, pins[n], env, cap)
                for n in (
                    "喜茂別町",
                    "留寿都村",
                    "余市町",
                    "仁木町",
                    "京極町",
                    "蘭越町",
                    "赤井川村",
                )
            }
            rows = ledger(pipeline(pins, env))
        join(rows, lookup)
        doc["rows"] = rows
        for n in BELT + NORTH:
            if n in BELT:
                active = [r for r in rows if r["town"] == n and r.get("lots")]
            else:
                singles = north_candidates(n, pins[n], env, cache)
                surveys = singles + northern_sets(n, pins[n], env, cache, singles)
                doc["northern"][n] = surveys
                active = [r for r in surveys if "keys" in r]
                for r in active:
                    r["live"] = "unmeasured"
            if active:
                evaluate(n, active, pins[n], env, cap, doc)
                doc["extensions"].extend(
                    expand(n, active, pins[n], env, cap, cache, doc)
                )
        annotate_lots(doc, env, cap)
        doc.update(
            controls=sorted(cap.controls),
            manifest=cap.manifest,
            downloaded=sorted(cap.downloaded),
            coarse=cache.pins,
        )
        space()
    return doc


def annotate_lots(doc, env, cap):
    for k, v in doc["lots"].items():
        g = sh.geometry.shape(v["geometry"])
        if v["review"]:
            clips = whole.intersections(g, env)
            v["clips"] = {key: sh.geometry.mapping(clips[key]) for key in v["review"]}
        if "profile" in v and "relief" not in v:
            keys = view.keys(g)
            cap.acquire(keys)
            if not set(keys) - cap.verified.keys():
                with patch.object(lidar, "load", cap.load):
                    _, _, ratio, relief, _ = lidar.surface(g)
                    if ratio == 1:
                        v.update(relief=relief, relief_source="DEM1A")
            if "relief" not in v:
                v["relief_reason"] = "No complete elevation sample"


def travel(g, table):
    from snowrecon_access import distance

    point = g.centroid.coords[0]
    pools = defaultdict(list)
    for i, p in enumerate(table["points"]):
        if p[-2] <= 0:
            continue
        if len(p) == 10:
            pools["airstrip"].append(i)
            if p[2] == "public":
                pools["public"].append(i)
            if p[5]:
                pools["airline"].append(i)
            if p[6]:
                pools["major"].append(i)
        else:
            pools["town"].append(i)
            if p[1] >= 50000:
                pools["city50k"].append(i)
            if p[1] >= 100000:
                pools["city100k"].append(i)
    result = {}
    for name, ids in pools.items():
        km, i = min((distance(point, table["points"][i][-2:]), i) for i in ids)
        p = table["points"][i]
        result[name] = [p[1 if len(p) == 10 else 0], km, i]
    return result


SOURCE_HASHES = {
    "136": "bfcb151dfec94f0eef1bec47fae1e6d29d3c99b5806c063348d82919ea34ab72",
    "138": "7e5138812d6f5a3dd34e2b863ae54d7caeb885cd0f729905b8af51cdbbe0db27",
    "143": "62e8d76b6634d3f1f630e21eada84c818c0555d70ebed22e92a8915cc9c5ff41",
    "174": "81ffbddcc1ce7c011268ff6ab7e3041c40ecc72c7e9098163e057f3f572abb08",
    "223": "a074f58740f3c8a7cb2fdc00d9d356347799dac5a7373f8fc633af09d552acf3",
    "228": "37fc315f473bde1b8b1acea4cbe59e216461cd6e17483d8431c4207d4451fc6e",
}


def exclusions():
    outside = []
    ledger([], outside)
    return outside


def source_table(rows):
    outside = exclusions()
    out = {}
    for pr, (path, sha) in SOURCES.items():
        src = b.read(path)
        original = src.get("belt_resume", src.get("towns", src.get("groups")))
        subset = [r for r in rows if r["pr"] == pr]
        by_town = Counter(r["town"] for r in subset)
        out[str(pr)] = dict(
            commit=sha,
            path=path,
            records=len(subset),
            out_of_scope=dict(Counter(r["town"] for r in outside if r["pr"] == pr)),
            towns={n: by_town[n] for n in BELT},
            payload_sha256=hashlib.sha256(
                json.dumps(original, sort_keys=True).encode()
            ).hexdigest(),
        )
    require(
        {k: v["payload_sha256"] for k, v in out.items()} == SOURCE_HASHES,
        "legacy source drift",
    )
    return out


def deficit(r):
    m = r.get("metrics", {})
    return max(
        0,
        150 - (m.get("relief_1a") or 0),
        min(
            max(150 - (m.get("median") or 0), 135 - (m.get("p25") or 0)),
            150 - min(m.get("graded_3m") or 0, m.get("graded_5m") or 0),
        ),
    )


def order(r):
    m = r["metrics"]
    return (
        r["town"] in NORTH,
        len(r["lots"]),
        len(m["needs"]),
        bool(r["review"]),
        bool(m.get("avoidance")),
        -len(r.get("view", {}).get("clear", [])),
        not m.get("both"),
        min(r["lifts"].values()),
        m.get("cat_km_per_100m", float("inf")),
        m.get("road_m") or 0,
        r["geometry_hash"],
    )


def all_rows(doc):
    yield from doc["rows"]
    yield from doc["extensions"]
    for rows in doc["northern"].values():
        yield from rows


def snow_figures(m, cells, fits):
    code = b.climate.mesh_code(*m["low"][::-1])
    _, region, old_depth, new_depth, *_ = cells[code]
    figures = {}
    for source, depth in zip(("G02-12", "G02-22"), (old_depth, new_depth)):
        fit = fits[b.climate.region_key(source)][region]
        floor, se = fit["mesh_cm_star"], fit["mesh_se_cm"]
        require(b.climate.verdict(depth, floor, se) == m["snow"][source], "snow mismatch")
        figures[source] = dict(mesh=code, depth_cm=depth, floor_cm=floor, margin_cm=depth-floor,
                               shortfall_cm=max(0, floor-depth), pass_cm=floor+se,
                               pass_gap_cm=max(0, floor+se-depth))
    return figures


def reconcile(doc):
    doc["out_of_scope"] = exclusions()
    doc["sources"] = source_table(doc["rows"])
    cells = b.read(inputs.FLOOR_CURRENCY)["cells"]
    fits = b.read("data/snowrecon_snowline.json")
    for r in [*doc["rows"], *doc["extensions"], *doc["cards"].values()]:
        if r["status"] == "snow":
            m = r["metrics"]
            m["snow_figures"] = snow_figures(m, cells, fits)
    return doc


def summarize(doc):
    table = b.read("docs/snowrecon_access.json")
    lifts = b.read(inputs.SAPPORO_VERIFIED)["lifts"]
    known = published()
    doc["northern_cells"] = {n: len(base.cells(n)) for n in NORTH}
    doc["matches"] = dict(
        Counter(r.get("audit", "not_reconstructed") for r in doc["rows"])
    )
    for r in doc["rows"]:
        if "clip_iou" in r:
            r["agreement_pct"] = 100 * r["clip_iou"]
            r["agreement_gap_pp"] = max(0, 95 - r["agreement_pct"])
    for n, rows in doc["northern"].items():
        margins = {
            r["lots"][0]: r["margin"] for r in rows if r["stage"] == "northern_single"
        }
        for r in doc["extensions"]:
            if r["town"] == n:
                r["margin"] = max(
                    (margins[k] for k in r["lots"] if k in margins), default=None
                )
    doc.update(
        sources=source_table(doc["rows"]),
        sites=[],
        closest={},
        cards={},
        slivers={k: v["overlaps"] for k, v in doc["lots"].items() if v["review"]},
    )
    for r in all_rows(doc):
        if not r.get("geometry_hash"):
            continue
        if "metrics" in r:
            m = r["metrics"]
            if m.get("mode") == "graded":
                m["terrain_needs"] = ["return_graded"]
            if m.get("snow"):
                m["both"] = all(v == "pass" for v in m["snow"].values())
        key = r["geometry_hash"]
        r["existing"] = key in known or key[:12] in known
        g = sh.union_all(
            [sh.geometry.shape(doc["lots"][k]["geometry"]) for k in r["lots"]]
        )
        r["lifts"] = {
            k: core.hav_km(g.centroid.coords[0][::-1], v["point"][::-1])
            for k, v in lifts.items()
            if k != "furano"
        }
        r["travel"] = travel(g, table)
        m = r.get("metrics", {})
        if m.get("median") is not None:
            r["deficit_m"] = deficit(r)
        if r["status"] == "eligible" and not r["existing"]:
            doc["sites"].append(r)
        if key not in doc["cards"] or r.get("seed"):
            doc["cards"][key] = r
    doc["sites"] = list(
        {r["geometry_hash"]: r for r in sorted(doc["sites"], key=order)}.values()
    )
    for n in BELT + NORTH:
        choices = [r for r in doc["cards"].values() if r["town"] == n]
        doc["closest"][n] = [
            r["geometry_hash"]
            for r in sorted(
                choices,
                key=lambda r: (
                    r.get("deficit_m", float("inf")),
                    max(0, (r.get("metrics", {}).get("road_m") or 0) - 1000),
                    len(r["lots"]),
                    r["geometry_hash"],
                ),
            )[:5]
        ]
    doc["outside_order"] = [
        r["geometry_hash"]
        for r in sorted(
            (r for r in doc["cards"].values() if r["town"] in NORTH),
            key=lambda r: (
                r["travel"]["airline"][1],
                r["travel"]["town"][1],
                -r["margin"],
                len(r["lots"]),
            ),
        )
    ]
    for n in NORTH:
        doc["closest"][n] = [
            k for k in doc["outside_order"] if doc["cards"][k]["town"] == n
        ][:5]
    doc["census"] = {
        n: dict(Counter(r["status"] for r in all_rows(doc) if r["town"] == n))
        for n in BELT + NORTH
    }
    return reconcile(doc)


def packets(doc):
    def encode(header, rows):
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header.split())
        w.writerows(rows)
        return buf.getvalue()

    def fields(r):
        m = r.get("metrics", {})
        return [
            r.get("pr"),
            r.get("path"),
            r["town"],
            r["stage"],
            r.get("geometry_hash") or r.get("outline"),
            len(r.get("lots", [])) or None,
            " ".join(r.get("lots", [])),
            r.get("live"),
            r["status"],
            r.get("audit"),
            r.get("clip_iou"),
            r.get("area"),
            r.get("short_m2"),
            r.get("coarse"),
            r.get("short_m"),
            r.get("cell"),
            r.get("margin"),
            r.get("deficit_m"),
            *[
                m.get(k, r.get(k))
                for k in (
                    "coverage_ratio",
                    "relief_1a",
                    "median",
                    "p25",
                    "graded_3m",
                    "graded_5m",
                    "steep",
                    "road_m",
                )
            ],
            m.get("steep_result", {}).get("verdict"),
            " ".join(m.get("needs", [])),
            " ".join(r.get("missing", [])),
            r.get("covered_by"),
            *[m.get("snow_figures", {}).get(src, {}).get(field)
              for src in ("G02-12", "G02-22")
              for field in ("depth_cm", "floor_cm", "margin_cm", "shortfall_cm", "pass_cm", "pass_gap_cm")],
        ]

    def reviews():
        for town, k, v in [
            (r["town"], r["lots"][0], r)
            for n in NORTH
            for r in doc["northern"][n]
            if r["stage"] == "northern_single" and r.get("review")
        ]:
            for kind in v["review"]:
                yield [
                    town,
                    k,
                    "sliver_review",
                    kind,
                    *v["overlaps"][kind],
                    v["status"],
                ]
        for k, v in doc["lots"].items():
            if not v["review"]:
                continue
            related = [
                r
                for r in doc["cards"].values()
                if k in r["lots"]
                or any(k in doc["adjacent"].get(x, {}) for x in r["lots"])
            ]
            for kind in v["review"]:
                yield [
                    related[0]["town"],
                    k,
                    "sliver_review",
                    kind,
                    *v["overlaps"][kind],
                    " ".join(sorted({r["status"] for r in related if k in r["lots"]}))
                    or "adjoining",
                ]
        for key, r in doc["cards"].items():
            m = r.get("metrics", {})
            if (
                m.get("miss")
                or m.get("avoidance", {}).get("verdict") == "steep_warning"
            ):
                yield [
                    r["town"],
                    key,
                    "terrain_review",
                    json.dumps(m.get("miss")),
                    None,
                    None,
                    None,
                    r["status"],
                ]

    return {
        "": encode(
            "lots town geometry_hash 所在 地番 needs",
            (
                [
                    len(r["lots"]),
                    r["town"],
                    r["geometry_hash"],
                    v["所在"],
                    v["地番"],
                    " ".join(r["metrics"]["needs"]),
                ]
                for r in doc["sites"]
                for k in r["lots"]
                for v in [doc["lots"][k]["ref"]]
            ),
        ),
        "_review": encode(
            "town fingerprint review kind area_m2 percent width_m other_gates",
            reviews(),
        ),
        "_ledger": encode(
            "pr path town stage outline count lots live outcome audit iou area_m2 area_gap_m2 coarse_m coarse_gap_m mesh margin vertical_gap_m coverage relief_m median_m p25_m graded3_m graded5_m steep_m road_m avoidance needs missing covered_by depth12_cm floor12_cm margin12_cm shortfall12_cm pass12_cm pass_gap12_cm depth22_cm floor22_cm margin22_cm shortfall22_cm pass22_cm pass_gap22_cm",
            (fields(r) for rows in (all_rows(doc), doc["out_of_scope"]) for r in rows),
        ),
    }


def publish(doc):
    require(
        not doc["sites"],
        "Qualifying sites require view verification and Plot Swipe registration before release",
    )
    space()
    for suffix, text in packets(doc).items():
        (ROOT / f"data/snowrecon_legacy_rejudge{suffix}.csv").write_text(text)
    (ROOT / REPORT).write_text(
        json.dumps(
            inputs.stamped(REPORT, doc),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
    print(
        len(doc["rows"]),
        "legacy records",
        len(doc["extensions"]),
        "extensions",
        len(doc["sites"]),
        "lookup sites",
    )
    print(doc["census"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sources", choices=[",".join(map(str, SOURCES))], required=True
    )
    parser.add_argument("--max-new-tiles", type=int, default=4000)
    args = parser.parse_args()
    require(0 <= args.max_new_tiles <= 4000, "tile limit")
    publish(summarize(run(args.max_new_tiles)))
