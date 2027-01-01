"""Recheck the earlier Idaho and Washington parcel outlines without owner data."""

import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import snowrecon_se103 as se
from snowrecon_se103 import (
    W,
    e,
    g,
    k,
    m,
    read,
    save,
    scan,
    sh,
    shared_footprint,
    transform,
    u,
)

D = se.D.parent / "rescreen106"
WA = {
    "53" + str(i).zfill(3): c
    for i, c in [
        (15, "Cowlitz"),
        (33, "King"),
        (37, "Kittitas"),
        (39, "Klickitat"),
        (7, "Chelan"),
        (77, "Yakima"),
        (53, "Pierce"),
        (41, "Lewis"),
        (47, "Okanogan"),
        (57, "Skagit"),
        (61, "Snohomish"),
        (59, "Skamania"),
        (73, "Whatcom"),
        (63, "Spokane"),
        (51, "Pend Oreille"),
        (65, "Stevens"),
        (19, "Ferry"),
        (13, "Columbia"),
        (23, "Garfield"),
        (3, "Asotin"),
    ]
}


def data(name):
    return read(D.parent / (name + ".json"))


def catalog():
    rows = {}

    def add(pr, section, key, c, ids, status, owner="ownership_unverified", **kwargs):
        label = f"{pr}/{section}/{key}"
        assert label not in rows
        rows[label] = dict(county=c, ids=ids, old=status, ownership=owner, **kwargs)

    for pr, folder in [(636, "private91"), (651, "id95"), (666, "king101")]:
        for p in sorted((D.parent / folder).glob("*/layouts.json")):
            region = p.parent.name
            if region not in ("Front", "Owyhee") and pr == 666:
                continue
            for key, x in read(p).items():
                add(
                    pr,
                    region,
                    key,
                    x["county"],
                    x["ids"],
                    x["status"],
                    x["ownership"],
                    land=x.get("land", "unresolved"),
                    ranks=x["ranks"],
                    folder=folder,
                )
    for key, x in data("bitterroot80/report").items():
        if x["state"] == "ID":
            add(
                594,
                "Idaho",
                key,
                "Idaho",
                x["lots"],
                x["reason"],
                land=x.get("land", "unresolved"),
            )
    for key, x in data("id83/report").items():
        if x["county"] != "Klamath":
            add(
                604,
                "ID",
                key,
                x["county"],
                [key],
                str(x["outcome"]) if isinstance(x["outcome"], str) else "measured",
                land=x.get("land", "unresolved"),
            )
    adj = data("floor86/adjacency")
    for key, x in data("floor86/compare").items():
        codes = {adj[i]["county"] for i in x["lots"] if i in adj}
        c = WA["53" + next(iter(codes)).zfill(3)] if len(codes) == 1 else "unknown"
        add(613, "WA", key, c, x["lots"], x["after"])
    parents = {**data("gaps88/wa"), **data("gaps88/idaho")}
    for key, x in data("gaps88/layouts").items():
        add(
            622,
            "gaps",
            key,
            parents[x["parent"]]["county"],
            key.split("+"),
            x["status"],
            land=x.get("land"),
        )
    for key, x in data("id98/wa").items():
        add(655, "WA", key, x["county"], key.split("+"), x["status"])
    for key, x in data("king101/king")["rows"].items():
        add(666, "King", key, "King", key.split("+"), x["status"], x["status"])
    for key, x in data("recovery93/pierce").items():
        add(
            644,
            "Pierce",
            key,
            "Pierce",
            key.removeprefix("Pierce-").split("+"),
            x["status"],
        )
    for key, x in data("recovery93/kootenai")["layouts"].items():
        add(
            644,
            "Kootenai",
            key,
            "Kootenai",
            key.split("+"),
            x["status"],
            land=x.get("land", "unresolved"),
        )
    for key, x in data("floor86/idaho").items():
        add(613, "ID", key, parents[key]["county"], key.split("+"), x["status"])
    save(W / "catalog", rows)
    print(Counter(x["county"] for x in rows.values()))


def service(c):
    if c in WA.values():
        return u.f.URL, "ORIG_PARCEL_ID"
    src = data("id95/sources")["counties"].get(c)
    if src:
        return src["url"], src["parcel_key"]
    if c in ("Bonner", "Boundary", "Benewah") and c in g.SERV:
        return g.SERV[c][:2]
    return u.parcel_url(c), {"Adams": "PARCEL_ID", "Idaho": "PS_PAR_15"}.get(
        c, m.source(c)[1].split(",")[0]
    )


def fetch():
    counties = defaultdict(set)
    for x in read(W / "catalog").values():
        counties[x["county"]].update(x["ids"])
    jobs = []
    for c, ids in sorted(counties.items()):
        if c == "unknown":
            continue
        for j in range(0, len(ids), 20):
            jobs.append((c, sorted(ids)[j : j + 20], W / f"{c}-{j}.geo"))

    def one(job):
        c, batch, file = job
        if file.exists():
            return
        url, field = service(c)
        clause = (
            field
            + " IN ("
            + ",".join("'" + v.replace("'", "''") + "'" for v in batch)
            + ")"
        )
        if c in WA.values():
            clause += (
                f" AND COUNTY_NM='{int(next(k[2:] for k, v in WA.items() if v == c))}'"
            )
        if url == m.source("Valley")[0]:
            clause += f" AND County='{c}'"
        try:
            features = e.get(
                url + "/query",
                where=clause,
                outFields=field,
                outSR=4326,
                geometryPrecision=9,
                f="geojson",
            )["features"]
            res = defaultdict(list)
            for x in features:
                i = (
                    str(next(iter(x["properties"].values()))).strip()
                    if len(x["properties"]) == 1
                    else str(x["properties"][field]).strip()
                )
                if i in batch and x["geometry"]:
                    res[i].append(x["geometry"])
            save(file, dict(res))
            print(file.name, len(batch), len(res), flush=True)
        except (OSError, ValueError, KeyError) as exc:
            print(file.name, type(exc).__name__, flush=True)

    with e.ThreadPoolExecutor(5) as pool:
        list(pool.map(one, jobs))


def geos():
    a = defaultdict(dict)
    for p in sorted(W.glob("*.geo")):
        for i, vals in read(p).items():
            if len(vals) > 1 and p.name.startswith("Lewis-"):
                prev = data("private91/South-Cascades/layouts")["Lewis-" + i]
                vals = [
                    v
                    for v in vals
                    if transform(scan.edge.xy, sh.geometry.shape(v)).area
                    == prev["area_m2"]
                ]
            if len(vals) == 1:
                a[p.name.split("-")[0]][i] = e.fs.polygon(
                    sh.make_valid(sh.geometry.shape(vals[0]))
                )
    return a


def masks():
    for c, lots in geos().items():
        area = sh.GeometryCollection(list(lots.values())).envelope.buffer(0.002)
        print(c, len(lots), area.bounds, flush=True)
        for name, url, where in [
            ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
            ("idl", m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
        ]:
            if name == "idl" and c in WA.values():
                continue
            k.get_shapes(name + "-" + c, url, where, area, "OBJECTID")


def boundaries():
    for c, lots in geos().items():
        path = W / (c + ".cuts")
        if path.exists():
            continue
        masks = dict(k.blocks.base(c in WA.values()))
        for name in ("sma", "idl"):
            if name == "idl" and c in WA.values():
                continue
            src = W / (name + "-" + c)
            assert (src / "done").exists()
            masks[name] = sh.STRtree(u.valid(u.source(src)))
        out = {}
        for key, geo in lots.items():
            lot = transform(scan.edge.xy, geo)
            layers = {
                n: transform(scan.edge.xy, u.mask(t, geo.envelope.buffer(0.001)))
                for n, t in masks.items()
            }
            if "idl" in layers:
                layers["idl"] = lot.difference(layers["idl"])
            remainder, metrics = shared_footprint(lot, layers)
            out[key] = {
                "shape": remainder.wkb_hex,
                "metrics": metrics,
                "area_m2": lot.area,
            }
        save(path, out)
        print(c, len(out), flush=True)


@lru_cache(None)
def areas():
    import json

    file = next((scan.edge.mt.CACHE.parent / "openskimap").glob("78b31b*.geojson"))
    box = sh.box(-126, 41, -110, 50)
    values = {}
    for line in file.open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        f = json.loads(line.strip().rstrip(b","))
        n = f["properties"].get("name")
        if not n or not f["geometry"]:
            continue
        p = sh.make_valid(sh.geometry.shape(f["geometry"]))
        if box.intersects(p) and (
            f["properties"]["status"] == "operating" or n == "Spout Springs"
        ):
            values[n] = (p, f["properties"]["status"])
    return values


def maps():
    m.W = W
    if not (W / "shapes").exists():
        m.footprints()
    names = [
        "Schweitzer",
        "Silver Mountain",
        "Lookout Pass",
        "Sun Valley - Bald",
        "Sun Valley - Dollar",
        "Kelly Canyon",
        "Pebble Creek",
        "Pomerelle",
        "Magic Mountain",
        "Bogus Basin",
        "Tamarack Resort",
        "Brundage",
        "Grand Targhee",
        "Beaver Mountain",
        "49° North",
        "Mt. Spokane",
        "Bluewood",
        "Spout Springs",
    ]
    matched = {
        n: {"status": v, "type": p.geom_type}
        for n, (p, v) in areas().items()
        if any(n.startswith(a) for a in names)
    }
    assert all(any(n.startswith(a) for n in matched) for a in names)
    save(D / "areas.json", matched)


def checkmap(geo):
    tree, refs = se.previous.operating_shapes()
    fn = k.r.b.n.w.projector(geo.centroid.x)[0]
    p = transform(fn, geo)
    gaps = defaultdict(list)
    for j in tree.query(geo.envelope.buffer(0.002)):
        gaps[refs[j]["kind"]].append(p.distance(transform(fn, tree.geometries[j])))
    return {
        "inside_or_5m": min(gaps["ski_areas"], default=1e9) <= 5,
        "near_run_or_lift": min(gaps["runs"] + gaps["lifts"], default=1e9) <= 30,
    }


@lru_cache(None)
def traces(folder, region):
    return data(folder + "/" + region + "/corridors")


@lru_cache(None)
def contacts(folder, region):
    return data(folder + "/" + region + "/contacts")


@lru_cache(None)
def previous_layouts(folder, region):
    return data(folder + "/" + region + "/layouts")


def replay():
    metrics = {}
    flags = {}
    shapes = {}
    for c, lots in geos().items():
        cuts = read(W / (c + ".cuts"))
        metrics[c] = {i: v["metrics"] for i, v in cuts.items()}
        flags[c] = {i: checkmap(p) for i, p in lots.items()}
        shapes[c] = {i: sh.from_wkb(v["shape"]) for i, v in cuts.items()}
    save(D / "sources.json", metrics)
    save(D / "checks.json", flags)
    layouts = read(W / "catalog")
    queue = {}
    oldholds = {"boundary review", "partial corridor", "fragmented footprint"}
    for key, x in layouts.items():
        c = x["county"]
        ids = x["ids"]
        if any(i not in shapes[c] for i in ids):
            x["new"] = "unresolved duplicate county geometry"
            continue
        checks = [flags[c][i] for i in ids]
        if any(y["inside_or_5m"] for y in checks) or x.get("land") == e.EXCLUDED:
            x["land"] = e.EXCLUDED
        elif "RP38N14E270010A" in ids or any(y["near_run_or_lift"] for y in checks):
            x["land"] = "operating land review"
        else:
            x.setdefault("land", "unresolved")
        edge = x["max_m"] = max(
            max(v["depth_m"], v["width_m"]) for i in ids for v in metrics[c][i].values()
        )
        if edge > 5:
            x["new"] = "boundary review"
            continue
        p = sh.union_all([shapes[c][i] for i in ids])
        parts = x["parts"] = len(sh.get_parts(p))
        if parts != 1:
            x["new"] = "fragmented footprint"
            continue
        if "ranks" in x:
            lines = traces(x["folder"], key.split("/")[1])
            cand = [lines[r - 1] for r in x["ranks"]]
            x["outside_m"] = {
                str(t["rank"]): sh.LineString(t["line"]).difference(p).length
                for t in cand
            }
            complete = [t for t in cand if not x["outside_m"][str(t["rank"])]]
            if not complete:
                x["new"] = "partial corridor"
                continue
            x["coarse_m"] = max(t["drop_m"] for t in complete)
            best = max(complete, key=lambda t: t["drop_m"])
            x["upper_m"] = best["upper"]["upper_m"]
            x["coarse_rank"] = best["rank"]
            assert best["upper"]["keep"]
        geo = transform(scan.edge.ll, p)
        fit = x["fit"] = k.r.f.fit(geo)
        status = scan.gate.floor_status(fit)
        if x["land"] == e.EXCLUDED:
            x["new"] = e.EXCLUDED
        elif "ranks" not in x:
            # The old measurement is a reference only. The audit does not
            # replace the prior ownership decision or issue a terrain verdict.
            x["new"] = "retained footprint"
        elif x["ownership"] not in ("single", "same record"):
            x["new"] = x["ownership"]
        elif status != "qualified":
            x["new"] = status
        elif x["old"] in oldholds:
            assert x["coarse_m"] >= scan.MIN and x["upper_m"] >= 50
            evidence = contacts(x["folder"], key.split("/")[1])[c]
            links = evidence["contacts"]
            if any(isinstance(links[i], dict) for i in ids):
                x.update(
                    new="adjacency pending",
                    reason="Prior adjacency unresolved. USGS product request timed out (504).",
                )
                continue
            connected = {ids[0]}
            for _ in ids:
                for i in tuple(connected):
                    connected.update(
                        y["lot"]
                        for y in links[i]
                        if y["same_record"] and y["shared_m"] > 0 and y["lot"] in ids
                    )
            assert connected == set(ids)
            x["records"] = {
                i: {
                    k: v
                    for k, v in evidence["flags"][i].items()
                    if k in ("recorded_class", "improved", "high_value", "public")
                }
                for i in ids
            }
            x["travel"] = previous_layouts(x["folder"], key.split("/")[1])[
                key.split("/")[2]
            ]["travel"]
            x["new"] = "newly eligible"
            queue[key] = sh.geometry.mapping(geo)
        else:
            x["new"] = x["old"]

    save(W / "queue", queue)
    save(W / "replay", layouts)
    print(Counter(x["new"] for x in layouts.values()), flush=True)
    print(Counter(k.split("/")[1] for k in queue), flush=True)


def start():
    k.r.setup()
    g.D = D
    k.r.b.n.LIMIT = 2**30


def run_native():
    start()
    rows = read(W / "replay")
    queue = read(W / "queue")
    plans = {}
    shapes = {}
    jobs = defaultdict(list)
    for key in sorted(
        queue, key=lambda i: (len(rows[i]["ids"]), -rows[i]["coarse_m"], i)
    ):
        row = rows[key]
        if row["land"] in (e.EXCLUDED, "operating land review"):
            continue
        if len(plans) >= 15:
            break
        name = f"r106-{len(plans) + 1:02}"
        geo = sh.geometry.shape(queue[key])
        label = "grid-" + row["county"]
        if row["county"] == "Idaho":
            label += "-east" if geo.centroid.x > -114.6 else "-west"
        jobs[label].append(geo)
        plans[name] = {"grid": label, "fit": row["fit"], "key": key}
        shapes[name] = queue[key]
    save(W / "plans", plans)
    save(W / "footprints", shapes)
    jobrows = {
        j: k.r.b.n.row(j, sh.union_all(v, grid_size=1e-11)) for j, v in jobs.items()
    }
    save(W / "jobs", jobrows)

    def query(j):
        job = jobrows[j]
        if (W / (j + ".json")).exists():
            return
        a = k.r.c.a.e.a
        _, poly, inv = a.route.project(job)
        bounds = transform(inv, poly.buffer(500).envelope).bounds
        result = e.get(
            a.route.TNM,
            bbox=",".join(map(str, bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=50,
            outputFormat="JSON",
        )
        assert result["total"] == len(result["items"])
        save(W / (j + ".json"), sorted({v["downloadURL"] for v in result["items"]}))
        print(j, bounds, len(result["items"]), flush=True)

    with e.ThreadPoolExecutor(3) as pool:
        list(pool.map(query, jobrows))
    se.previous.native()


def se8():
    import os
    import shutil

    start()
    src = Path(os.environ["SE103_WORK"])
    grid = "se103-4"
    old = data("se103/grids")[grid]
    assert read(src / (grid + ".identity")) == old["identity"]
    assert read(src / grid / "block.info")["sha256"] == old["info"]["sha256"]
    if not (W / grid).exists():
        shutil.copytree(src / grid, W / grid)
    shutil.copyfile(src / (grid + ".identity"), W / (grid + ".identity"))
    rows = data("se103/layouts")
    cases = {
        i: {"fit": x["fit"], "grid": grid}
        for i, x in rows.items()
        if x["status"] == "pending_lidar"
    }
    assert len(cases) == 8
    oldgeo = read(src / "allgeo")
    for key in cases:
        geo = sh.geometry.shape(oldgeo[key])
        epsg, q, _ = g.gate.rt.project(k.r.b.n.row(key, geo))
        assert epsg == old["info"]["epsg"] and sh.box(*old["info"]["bounds"]).contains(
            q.buffer(55)
        )
    save(W / "footprints", {i: oldgeo[i] for i in cases})
    save(W / "plans", cases)
    g.measure(grid)
    save(
        D / "bear.json",
        {i: native_result(i, rows[i], data("se103/overlaps")) for i in cases},
    )


def native_result(name, row, metrics):
    t = read(W / (name + ".result"))
    assert t["fit"]["floor_m"] == row["fit"]["floor_m"]
    verdict = "pending_lidar_final"
    if not t["missing"]:
        t["shortfall_m"] = 150 - t["return_m"]
        verdict = scan.gate.decision(
            k.r.f.inputs(t),
            row["fit"],
            native_verified=True,
            lots=[metrics[i] for i in row["ids"]],
            cat_clear=t["routes"]["cat"]["clear"],
            descent_clear=t["routes"]["return"]["clear"],
            land=row["land"],
        )
    assert verdict != "pass"
    return {
        "status": verdict,
        "measurement": t,
        "land": row["land"],
        "travel": row["travel"],
    }


def finish():
    plans = read(W / "plans")
    rows = read(W / "replay")
    metrics = read(D / "sources.json")
    native = {}
    grids = {}
    for name, job in plans.items():
        key = job["key"]
        x = rows[key]
        label = job["grid"]
        checks = read(W / (label + ".identity"))
        assert (
            checks
            and sum(i["valid"] for i in checks) > 0
            and all(i["resolution_m"] == 1 and not i["different"] for i in checks)
        )
        grids[label] = {
            "identity": checks,
            "info": read(W / (label + ".info")),
            "products": read(W / (label + ".json")),
        }
        old = previous_layouts(x["folder"], key.split("/")[1])[key.split("/")[2]]
        x["travel"] = old["travel"]
        x["grid"] = label
        native[key] = native_result(name, x, metrics[x["county"]])
        x["new"] = native[key]["status"]
    save(D / "native.json", native)
    save(D / "grids.json", grids)
    for key, x in rows.items():
        if x["new"] == "newly eligible":
            x["new"] = "pending_lidar"
            x["reason"] = (
                "USGS product lookup failed and timed out (504)"
                if x["county"] == "Adams"
                else "15-layout limit, fewer lots then largest complete coarse return first"
            )
        if x.get("land") == e.EXCLUDED:
            x["new"] = e.EXCLUDED
        if "RP38N14E270010A" in x["ids"]:
            x.update(
                new="operating land review",
                reason="Same record as land crossed by ski runs. No operating polygon match. Excluded from advancement.",
            )
        if x["new"] in ("deferred", "pending_lidar") and "reason" not in x:
            x["new"] = "prior pending lidar"
            x["reason"] = "Previous allocation. Outside newly eligible subset."
        x["change"] = (
            "still over 5 m"
            if x.get("max_m", 0) > 5
            else "newly eligible"
            if key in read_queue() and x["new"] != "operating land review"
            else "unresolved"
            if "duplicate" in x["new"]
            else "unchanged eligibility"
        )
    for key, t in read(D / "holds.json").items():
        x = rows[key]
        x.update(
            coarse_m=t["best_m"],
            travel=data("bitterroot80/report")[key.split("/")[-1]]["getting_there_km"],
        )
        if any(u["keep"] for u in t["upper"]):
            x.update(
                new="ownership_unverified",
                reason="Supplemental parcel hold. Coarse gates cleared, original record and forest contact unresolved. Native allocation exhausted.",
                change="unresolved",
            )
        else:
            x.update(new="upper shortfall")
    current = data("se103/layouts")
    bear = read(D / "bear.json")
    for key, v in data("se103/comparison").items():
        x = current[key]
        rows["672/SE/" + key] = {
            "county": key.split("-")[0],
            "ids": x["ids"],
            "old": v["old"]["status"],
            "new": bear[key]["status"] if key in bear else x["status"],
            "ownership": "single" if len(x["ids"]) == 1 else "same record",
            "max_m": x["edge_max_m"],
            "coarse_m": x["terrain"]["best_m"],
            "land": x["land"],
            "change": "still over 5 m"
            if x["edge_max_m"] > 5
            else "unchanged eligibility",
            "source_ref": "../se103/comparison.json",
        }
    excluded = [
        x
        for c in read(g.ROOT / "data/id102/review.json")["cards"]
        for x in c["sites"]
        if x["rule10"] == e.EXCLUDED
    ]
    assert len(excluded) == 48
    for x in excluded:
        key = "669/Clearwater/" + "+".join(map(str, x["parts"]))
        rows[key] = {
            "old": e.EXCLUDED,
            "new": e.EXCLUDED,
            "land": e.EXCLUDED,
            "change": "unchanged eligibility",
            "county": "Clearwater",
            "ids": x["parts"],
            "source_ref": "../../../data/id102/review.json",
        }
    rows = dict(
        sorted(
            rows.items(),
            key=lambda kv: (
                kv[1]["new"] == e.EXCLUDED,
                kv[1]["new"] == "operating land review",
                kv[0],
            ),
        )
    )
    save(D / "diff.json", rows)
    print(Counter(x["change"] for x in rows.values()), flush=True)
    save(D / "summary.json", summary(rows))


def summary(rows):
    import hashlib
    import inspect
    import json

    meters = {}
    for label, folder in [
        ("replay", W),
        ("bear", W.with_name(W.name + "bear")),
        ("wa", W.with_name(W.name + "wa")),
    ]:
        size = int((folder / "bytes").read_text())
        if label == "wa":
            size += sum(b - a + 1 for _, a, b, _ in read(D / "Blues-ranges.json"))
        disk = list(map(int, (folder / "disk").read_text().split()))
        meters[label] = {"bytes": size, "disk": disk}
    assert sum(x["bytes"] for x in meters.values()) < 2**30
    assert all(min(x["disk"]) >= 6 * 2**30 for x in meters.values())
    return {
        "checked": "2027-01-01",
        "meters": meters,
        "controls": json.loads((W / "cal.log").read_text().splitlines()[-1]),
        "pins": read(W / "pins"),
        "s2": k.r.c.SHA,
        "private": scan.PIN,
        "footprint": hashlib.sha256(
            inspect.getsource(shared_footprint).encode()
        ).hexdigest(),
        "pr": {
            pr: Counter(
                v["change"] for key, v in rows.items() if key.startswith(pr + "/")
            )
            for pr in sorted({k.split("/")[0] for k in rows})
        },
        "outcomes": Counter(x["new"] for x in rows.values()),
    }


@lru_cache(None)
def read_queue():
    return read(W / "queue")


def parcel_holds():
    from unittest.mock import patch

    cuts = read(W / "Idaho.cuts")
    rows = read(W / "replay")
    tile = scan.dem("n47w115")
    with scan.rio.open(tile) as ds:
        available = ([tile], sh.STRtree([sh.box(*ds.bounds)]))
    results = {}
    for key, x in rows.items():
        if x["old"] != "parcel hold" or x["new"] != "retained footprint":
            continue
        p = sh.union_all([sh.from_wkb(cuts[i]["shape"]) for i in x["ids"]])
        assert sh.box(*available[1].geometries[0].bounds).covers(
            transform(scan.edge.ll, p.envelope.buffer(900))
        )
        with patch.object(e, "mosaics", return_value=available):
            t = e.traversal(p, x["fit"])
        assert t["missing"] == 0
        results[key] = t
        print(key, t["best_m"], any(v["keep"] for v in t["upper"]), flush=True)
    save(D / "holds.json", results)


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()

if __name__ == "__mp_main__":
    k.r.c.a.e.guard = k.r.guard
    k.r.c.a.e.WORK = W
