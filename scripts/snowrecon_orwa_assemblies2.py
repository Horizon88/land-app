"""Replay northwest mask candidates, then expand unused private seeds under R0."""

import hashlib
import json
import shutil
from collections import Counter, defaultdict
from unittest.mock import patch

import shapely as sh
import snowrecon_mtidwy_assemblies as growth
import snowrecon_pnw_expand as prev
from pyproj import Transformer
from shapely.ops import transform
from snowrecon_pnw_expand import a, mt, p, read, rec, sweep, us

SLUG = "orwa-assemblies-2"
OUT = a.ROOT / SLUG
WORK = p.WORK.parent / SLUG
PRODUCT = f"docs/snowrecon_us/{SLUG}/index.json"
EAST = (184, 185, 203, 204, 223)
WEST = (250, 251, 269, 270, 308, 328, 347)
CELLS = EAST + WEST
FIELDS = {
    "WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD",
    "Union": "MapTaxlot,ORTaxlot",
    "Umatilla": "map_tax",
    "Grant": "MapTaxlot",
    "Baker": "MapTaxlot",
}


def guard():
    free = shutil.disk_usage(WORK).free
    size = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    if free < 5 * a.GIB or size >= 2 * a.GIB:
        raise RuntimeError((free, size))
    return free, size


def digest(data):
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def replay_group(cell, code, lots, shapes, component, stats):
    """Observe the original route loop, including discarded rows and cheap rejects."""
    rows = []
    original = mt.assemblies
    measure = sweep.c.belt.measure

    def record(*args):
        r = measure(*args)
        rows.append(
            {
                k: r[k]
                for k in (
                    "parcel",
                    "tier",
                    "binding_gate",
                    "floor_m",
                    "floor_verdict",
                    "drop",
                    "return_15_25_m",
                    "road_m",
                )
            }
        )
        return r

    def observed(polys):
        for group in original(polys):
            before = stats.copy()
            yield group
            for key in ("road_reject", "relief_reject", "invalid"):
                if stats[key] > before[key]:
                    rows.append(
                        {
                            "parcel": "+".join(group),
                            "tier": "screen",
                            "binding_gate": key,
                        }
                    )

    with (
        patch.object(mt, "assemblies", observed),
        patch.object(sweep.c.belt, "measure", record),
    ):
        p.route(cell, code, lots, shapes, stats)
    for r in rows:
        r.update(code=code, component=component)
    return rows


def replay():
    print("preflight", guard(), flush=True)
    for source, fields in FIELDS.items():
        if p.SOURCES[source][1] != fields or p.probe(source)["fields"] != fields:
            raise ValueError(source)
    active = p.active(read(p.OUT / "fits.json")["rows"])
    groups, stats, shapes, _ = p.classify(active)
    records = p.read_data(active)[0]
    expected = read(p.OUT / "report.json")["windows"]
    recovery = read(a.ROOT / "pnw-recovery/audit.json")["sources"]["219"]["ids"]
    with rec.env():
        for k in CELLS:
            print("cell", k, guard(), flush=True)
            rows = []
            for (cell, code), gs in sorted(groups.items()):
                if cell == k:
                    rows.extend(replay_group(k, code, gs, shapes[k], 1, stats[k]))
            for field in (
                "private",
                "routed",
                "road_reject",
                "relief_reject",
                "pass",
                "fail",
                "unverified",
                "near",
                "discretion",
            ):
                if stats[k][field] != expected[f"cell-{k}"][field]:
                    raise ValueError(
                        (k, field, stats[k][field], expected[f"cell-{k}"][field])
                    )
            for r in rows:
                r["source"] = "pnw-sweep"
            for item in recovery:
                if item["cell"] != k or item["status"] != "private":
                    continue
                code, pid = item["code"], item["parcel"]
                raw, _ = prev.private_parts({(code, pid): records[code, pid]})
                if len(raw) != item["components"]:
                    raise ValueError(pid)
                for (_, _, i), g in raw.items():
                    for r in replay_group(
                        k, code, {pid: g}, shapes[k], i, sweep.c.counts()
                    ):
                        rows.append(dict(r, source="pnw-recovery"))
            print(k, Counter(r["binding_gate"] for r in rows), flush=True)
            p.save(WORK / f"{k}.replay", rows)


def blocked():
    seen = {
        (m["code"], m["parcel"])
        for v in read(a.OUT / "assemblies.json")["rows"]
        for m in v["audit"]["members"]
    }
    for s in read(a.OUT / "seeds.json")["rows"]:
        seen.update((s["snowrecon_id"][4:9], pid) for pid in s["parcel"].split("+"))
    return seen


def source(code):
    return "WA" if code.startswith("53") else p.counties()[code][0]


def pools():
    used = blocked()
    published = {
        v["snowrecon_id"]
        for name in ("pnw-sweep", "pnw-recovery")
        for v in a.deck(name)
    }
    rows = []
    for k in CELLS:
        raw, _ = prev.private_parts(p.read_data([{"cell": k}])[0])
        for r in read(WORK / f"{k}.replay"):
            code = r["code"]
            parts = r["parcel"].split("+")
            keys = [(code, pid, r["component"]) for pid in parts]
            uid = (
                "PNW-" + code + "-" + r["parcel"].replace("+", "-").replace(" ", "")
                if r["source"] == "pnw-sweep"
                else f"REC-{code}-{r['parcel']}-{r['component']}"
            )
            g = sh.union_all([raw[key] for key in keys])
            tree, managers = p.public(p.STATES[code[:2]])
            forest = any(
                managers[i] in (("USFS",) if k in EAST else ("USFS", "SDNR"))
                for i in tree.query(g, predicate="touches")
            )
            gate = r["binding_gate"]
            pool = "b" if r["tier"] == "screen" else "a"
            if pool == "b":
                pt = g.centroid
                r["floor_m"] = us.floor(pt.y, pt.x)["floor_m"]
            reason = None
            if any(key[:2] in used for key in keys):
                reason = "wave_one"
            elif uid in published:
                reason = "published"
            elif gate in ("floor", "steep", "invalid"):
                reason = gate
            elif r.get("floor_m") is None or r.get("floor_verdict", "pass") != "pass":
                reason = "floor"
            elif pool == "b" and len(keys) > 1:
                reason = "not_single"
            elif pool == "b" and not forest:
                reason = "no_forest_contact"
            elif pool == "a" and (
                gate not in ("intermediate", "vertical", "capacity")
                or r["tier"] != "fail"
            ):
                reason = "other"
            entry = dict(
                r, cell=k, id=uid, pool=pool, forest_contact=forest, excluded=reason
            )
            rows.append(entry)
            if reason is None:
                print("seed", k, uid, flush=True)
                fetch(entry, g)
    p.save(WORK / "inventory.json", rows)


def fetch(seed, g):
    guard()
    k = seed["cell"]
    name = source(seed["code"])
    crs = 32611 if k in EAST else 32610
    box = transform(
        Transformer.from_crs(crs, 4326, always_xy=True).transform,
        p.to_metres(g, crs).buffer(2000),
    ).bounds
    path = WORK / (digest(seed) + ".lots")
    if path.exists():
        return
    fields = FIELDS[name]
    if fields != p.SOURCES[name][1]:
        raise ValueError(name)
    args = {
        "where": "1=1",
        "geometryType": "esriGeometryEnvelope",
        "geometry": ",".join(map(str, box)),
        "inSR": 4326,
    }
    count = p.request(name, **args, returnCountOnly="true")["count"]
    keys = sorted(p.request(name, **args, returnIdsOnly="true")["objectIds"] or [])
    if len(set(keys)) != count or len(keys) != count:
        raise ValueError("count")
    out = []
    for j in range(0, count, 250):
        ids = keys[j : j + 250]
        page = p.request(
            name,
            objectIds=",".join(map(str, ids)),
            outSR=4326,
            returnGeometry="true",
            outFields=fields,
            geometryPrecision=8,
            f="geojson",
        )
        if page.get("exceededTransferLimit") or len(page["features"]) != len(ids):
            raise ValueError("page")
        for f in page["features"]:
            props = f["properties"]
            if not set(props) <= set(fields.split(",")) | {p.probe(name)["oid"]}:
                raise ValueError("schema")
            key = p.identify(name, {field: props[field] for field in fields.split(",")})
            if key and key[0] == seed["code"] and f["geometry"]:
                out.append([key[1], f["geometry"]])
    p.save(path, out)
    print(len(out), guard(), flush=True)


DECKS = (*a.DECKS, "east-or", "pnw-assemblies", "central-cascades", "or-gaps")


def prior():
    matches = defaultdict(set)
    passed = defaultdict(set)
    for deck in DECKS:
        for r in a.deck(deck):
            ids = tuple(sorted(p.canonical(pid) for pid in r["parcel"].split("+")))
            county = r["county"]
            matches[county, ids].add(r["snowrecon_id"])
            if r["passed"]:
                for pid in ids:
                    passed[county, pid].add(r["snowrecon_id"])
    for entry in read(a.OUT / "assemblies.json")["rows"]:
        r = entry["row"]
        matches[
            r["county"],
            tuple(sorted(p.canonical(pid) for pid in r["parcel"].split("+"))),
        ].add(r["snowrecon_id"])
    return matches, passed


def refs(index, county, group):
    ids = tuple(sorted(p.canonical(pid) for pid in group))
    exact, passed = index
    return sorted(exact[county, ids].union(*(passed[county, pid] for pid in ids)))


def inventory(seed):
    code = seed["code"]
    records = defaultdict(dict)
    shapes = []
    for pid, geometry in read(WORK / (digest(seed) + ".lots")):
        g = sh.geometry.shape(geometry)
        if (
            not g.is_valid
            or g.is_empty
            or g.geom_type not in ("Polygon", "MultiPolygon")
        ):
            continue
        shapes.append((pid, g))
        records[code, pid][g.wkb] = (seed["cell"], g)
    raw, status = prev.private_parts(records)
    # Never join detached parts of the same taxlot.
    lots = {
        pid: g
        for (fips, pid, i), g in raw.items()
        if i == 1 and (fips, pid, 2) not in raw
    }
    for pid in seed["parcel"].split("+"):
        lots[pid] = raw[code, pid, seed["component"]]
    return lots, shapes, status


def frontage(g, public):
    length = growth.edge(g, public)
    return {
        "public_shared_m": length,
        "boundary_m": g.length,
        "inholding": length >= 0.75 * g.length,
    }


def expand():
    seeds = read(WORK / "inventory.json")
    index = prior()
    seen = {}
    stats = {}
    _, orid = p.existing()
    with rec.env():
        for s in seeds:
            if s["excluded"]:
                continue
            k, code, uid = s["cell"], s["code"], s["id"]
            print(k, uid, guard(), flush=True)
            crs = 32611 if k in EAST else 32610
            state = p.STATES[code[:2]]
            county = p.counties()[code][0]
            raw, shapes, status = inventory(s)
            lots = {pid: p.to_metres(g, crs) for pid, g in raw.items()}
            base = s["parcel"].split("+")
            box = sh.box(*sh.total_bounds(list(raw.values()))).buffer(0.01)
            tree, managers = p.public(state)
            ids = tree.query(box, predicate="intersects")
            fees = sh.make_valid(
                p.to_metres(sh.clip_by_rect(tree.geometries[ids], *box.bounds), crs)
            )
            public = sh.STRtree(fees)
            usfs = sh.STRtree(fees[managers[ids] == "USFS"])
            forest = sh.STRtree(
                [
                    g
                    for i, g in zip(ids, fees)
                    if managers[i] in (("USFS",) if state == "OR" else ("USFS", "SDNR"))
                ]
            )
            run = stats[uid] = {
                "land": status,
                "eligible": len(lots),
                "groups": [],
                "also_in": {},
                "repeated": [],
                "invalid": 0,
            }
            fresh = []
            for group in growth.grow(
                base,
                lots,
                lambda pid: True,
                lambda pid, lots=lots, forest=forest: growth.edge(lots[pid], forest),
                lambda pid, lots=lots, forest=forest: (
                    len(forest.query(lots[pid], predicate="dwithin", distance=50)) > 0
                ),
            ):
                ident = "OW2-" + code + "-" + digest(group)[:16].upper()
                poly = sh.union_all([lots[pid] for pid in group])
                if (
                    not poly.is_valid
                    or poly.geom_type != "Polygon"
                    or abs(poly.area - sum(lots[pid].area for pid in group)) > 0.01
                ):
                    run["invalid"] += 1
                    continue
                old = refs(index, county, group)
                geo = sh.union_all([raw[pid] for pid in group])
                if state == "OR":
                    old += sorted(
                        i
                        for i, h in orid.items()
                        if h.intersects(geo)
                        and h.intersection(geo).area > 0.01 * min(h.area, geo.area)
                    )
                if old:
                    run["also_in"]["+".join(group)] = old
                    continue
                run["groups"].append(ident)
                if ident in seen:
                    run["repeated"].append(ident)
                    seen[ident]["seeds"].append(uid)
                    continue
                seen[ident] = dict(
                    seeds=[uid],
                    links=growth.connections(group, lots),
                    public_crossed=False,
                    tribal_crossed=False,
                    **frontage(poly, public),
                )
                fresh.append((ident, group, poly, geo))
            if not fresh:
                continue
            area = sh.box(*sh.total_bounds([f[-1] for f in fresh]))
            context = [(pid, p.to_metres(g, crs)) for pid, g in shapes]
            codes = [
                c
                for c, (_, g) in p.counties().items()
                if area.buffer(0.025).intersects(g)
            ]
            with (
                patch.multiple(
                    mt,
                    CRS=crs,
                    project=Transformer.from_crs(4326, crs, always_xy=True).transform,
                    inverse=Transformer.from_crs(crs, 4326, always_xy=True).transform,
                ),
                p.terrain(area) as ds,
            ):
                roads = sweep.c.roads(area, codes)
                for ident, group, poly, geo in fresh:
                    top, low = prev.samples(ds, poly)
                    road = poly.distance(roads.geometries[roads.nearest(poly)])
                    r = sweep.c.belt.measure(
                        ds,
                        poly,
                        group,
                        "cell-" + str(k),
                        county,
                        road,
                        public,
                        usfs,
                        top - low,
                    )
                    r.update(
                        county=county,
                        area=county + ", " + state,
                        snowrecon_id=ident,
                        winter_status="unknown",
                    )
                    seen[ident]["row"] = r
                    print(r["parcel"], r["tier"], r["binding_gate"], flush=True)
                    if r["tier"] != "fail":
                        p.save(
                            WORK / (ident + ".map"),
                            {
                                "geometry": transform(
                                    mt.inverse, poly
                                ).__geo_interface__,
                                "parcels": [
                                    raw[pid].__geo_interface__ for pid in group
                                ],
                                "neighbors": sweep.swan.neighbors(context, group, poly),
                            },
                        )
            guard()
    p.save(WORK / "routes.json", {"per_seed": stats, "rows": list(seen.values())})


def plan(rows):
    def counts(entries):
        return {
            "records": len(entries),
            "a": sum(r["pool"] == "a" and not r["excluded"] for r in entries),
            "b": sum(r["pool"] == "b" and not r["excluded"] for r in entries),
            "excluded": Counter(r["excluded"] for r in entries if r["excluded"]),
        }

    fits = read(p.OUT / "fits.json")["rows"]
    return {
        "cells": [
            dict(
                cell=k,
                floor_m=fits[k]["floor_m"],
                **counts([r for r in rows if r["cell"] == k]),
            )
            for k in CELLS
        ],
        "totals": counts(rows),
        "regeneration_sha256": digest(rows),
        "rows": rows,
        "outside": {
            "Wallowas": "unverified R0",
            "Steens": "unverified R0",
            "Warners": "outside verified mask",
            "Grant and Baker foothills": "unverified cells excluded",
            "Douglas": "source gap",
        },
    }


def summary(seed_ids, results):
    selected = [v for v in results["rows"] if seed_ids.intersection(v["seeds"])]
    rows = [v["row"] for v in selected]
    sites = sweep.swan.pass_sites(rows)
    tiers = Counter(r["tier"] for r in rows)
    prior = {
        k: v
        for uid in sorted(seed_ids)
        for k, v in results["per_seed"][uid]["also_in"].items()
    }
    return {
        "seeds": len(seed_ids),
        "assemblies": len(rows) + len(prior),
        "routed": len(rows),
        "passes": tiers["pass"],
        "distinct_pass_sites": len(sites),
        "sites": sites,
        "tiers": {t: tiers[t] for t in sweep.swan.TIERS},
        "binding_gates": Counter(r["binding_gate"] for r in rows if r["binding_gate"]),
        "public_shared_m": sum(v["public_shared_m"] for v in selected),
        "inholding": sum(v["inholding"] for v in selected),
        "prior": len(prior),
        "also_in": prior,
        "new_ids": [r["snowrecon_id"] for r in rows if r["tier"] != "fail"],
    }


def report(rows, results):
    def area(cells):
        return summary(
            {r["id"] for r in rows if not r["excluded"] and r["cell"] in cells}, results
        )

    east = area(EAST)
    return {
        "areas": {
            "North Blues / Elkhorns": dict(east, closed_under_r0=east["passes"] == 0),
            "West Cascades": area(WEST),
        },
        "windows": {f"cell-{k}": area([k]) for k in CELLS},
        "totals": area(CELLS),
    }


def publish():
    from snowrecon_inputs import stamped

    rows = read(WORK / "inventory.json")
    data = read(WORK / "routes.json")
    seeds = {s["id"]: s for s in rows if not s["excluded"]}
    if set(seeds) != set(data["per_seed"]):
        raise ValueError("incomplete seed inventory")
    parts = {}
    for uid, s in seeds.items():
        raw, _, _ = inventory(s)
        for v in data["rows"]:
            if v["seeds"][0] != uid:
                continue
            for pid in v["row"]["parcel"].split("+"):
                key = s["code"] + ":" + pid
                geom = sh.geometry.mapping(raw[pid])
                if parts.setdefault(key, geom) != geom:
                    raise ValueError(key)
    data["parts"] = parts
    stats = report(rows, data)
    cards = []
    for v in data["rows"]:
        r = v["row"]
        if r["tier"] != "fail":
            cards.append(dict(r, **read(WORK / (r["snowrecon_id"] + ".map"))))
    cards.sort(key=lambda r: (us.tier_order(r), -r["score"], r["snowrecon_id"]))
    guard()
    OUT.mkdir(exist_ok=True)
    p.save(OUT / "seeds.json", plan(rows))
    p.save(OUT / "assemblies.json", data)
    p.save(OUT / "report.json", stats)
    p.save(OUT / "index.json", stamped(PRODUCT, {"rows": cards}))
    print(stats["totals"]["tiers"], guard())


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    if any(WORK.iterdir()):
        raise RuntimeError("Use empty scratch")
    replay()
    pools()
    expand()
    publish()
