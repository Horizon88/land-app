"""Pacific Northwest contact and intermediate-return expansion, wave three."""

import hashlib
import json
import os
import shutil
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh
import snowrecon_mtidwy_assemblies as asm
import snowrecon_pnw_expand as first
from pyproj import Transformer
from shapely.ops import transform
from snowrecon_pnw_expand import a, mt, p, read, rec, sweep, us
from snowrecon_public_contact import DISTANCES, TOLERANCE, public_contact
from snowrecon_terrain import segment_return

SLUG = "orwa-assemblies-3"
OUT = a.ROOT / SLUG
WORK = p.WORK.parent / SLUG
SECOND = Path(os.environ.get("SNOWRECON_ORWA2_DATA", a.ROOT / "orwa-assemblies-2"))
SHEET = a.ROOT / "east-or/evidence_sheet.json"
PRODUCT = f"docs/snowrecon_us/{SLUG}/index.json"
CAP = 8
WEST = (250, 251, 269, 270, 308, 328, 347)
EAST = (184, 185, 203, 204, 223)
FIELDS = {
    "WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD",
    "Union": "MapTaxlot,ORTaxlot",
    "Umatilla": "map_tax",
    "Grant": "MapTaxlot",
    "Baker": "MapTaxlot",
    "Lane": "maptaxlot",
    "Linn": "PIN",
    "Deschutes": "TAXLOT",
    "Marion": "TAXLOT",
    "Klamath": "MAPTAXLOT_",
}
AGENCIES = ("USFS", "WA DNR", "OR state forest")


def guard():
    free = shutil.disk_usage(WORK).free
    size = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    if free < 5 * a.GIB or size >= 2 * a.GIB:
        raise RuntimeError((free, size))
    return free, size


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def replay():
    import snowrecon_orwa_assemblies2 as w

    print("preflight", guard(), flush=True)
    seeds = read(SECOND / "seeds.json")
    if digest(seeds["rows"]) != seeds["regeneration_sha256"]:
        raise ValueError("wave two digest")
    candidates = [v for v in seeds["rows"] if v["tier"] == "screen"]
    active = p.active(read(p.OUT / "fits.json")["rows"])
    groups, stats, shapes, _ = p.classify(active)
    records = p.read_data(active)[0]
    recovery = read(a.ROOT / "pnw-recovery/audit.json")["sources"]["219"]["ids"]
    expected = read(p.OUT / "report.json")["windows"]
    extra = []
    with rec.env():
        for fit in active:
            k = fit["cell"]
            if k in WEST + EAST:
                continue
            total = expected[f"cell-{k}"]
            recovered = [
                v for v in recovery if v["cell"] == k and v["status"] == "private"
            ]
            if not (total["relief_reject"] + total["road_reject"] or recovered):
                continue
            print(k, guard(), flush=True)
            for (cell, code), gs in sorted(groups.items()):
                if cell != k:
                    continue
                for v in w.replay_group(k, code, gs, shapes[k], 1, stats[k]):
                    if v["tier"] == "screen":
                        extra.append(dict(v, source="pnw-sweep", cell=k))
            if any(
                stats[k][key] != total[key]
                for key in ("relief_reject", "road_reject", "routed")
            ):
                raise ValueError(k)
            for item in recovered:
                code, pid = item["code"], item["parcel"]
                raw, _ = first.private_parts({(code, pid): records[code, pid]})
                if len(raw) != item["components"]:
                    raise ValueError(pid)
                for (_, _, i), g in raw.items():
                    for v in w.replay_group(
                        k, code, {pid: g}, shapes[k], i, sweep.c.counts()
                    ):
                        if v["tier"] == "screen":
                            extra.append(dict(v, source="pnw-recovery", cell=k))
    rows = candidates + extra
    if len(rows) != sum(
        read(root / "report.json")["totals"][gate]
        for root in (p.OUT, rec.OUT)
        for gate in ("relief_reject", "road_reject")
    ):
        raise ValueError(len(rows))
    p.save(WORK / "rejects.json", rows)


def sizes(g, trees):
    return {
        name: [public_contact(g, t, d) for d in DISTANCES] for name, t in trees.items()
    }


def land(area, crs, state):
    tree, mgr = p.public(state)
    box = area.buffer(0.01)
    ix = tree.query(box, predicate="intersects")
    geoms = sh.make_valid(
        p.to_metres(sh.clip_by_rect(tree.geometries[ix], *box.bounds), crs)
    )
    trees = {"public": sh.STRtree(geoms), "USFS": sh.STRtree(geoms[mgr[ix] == "USFS"])}
    for name in AGENCIES[1:]:
        trees[name] = sh.STRtree(
            geoms[mgr[ix] == "SDNR"] if name.startswith(state) else []
        )
    return trees


def contacts():
    rows = read(WORK / "rejects.json")
    inventory = []
    for k in dict.fromkeys([*WEST, *EAST, *(r["cell"] for r in rows)]):
        raw, _ = first.private_parts(p.read_data([{"cell": k}])[0])
        for r in rows:
            if r["cell"] != k:
                continue
            code, pid, i = r["code"], r["parcel"], r["component"]
            if "+" in pid:
                continue
            geo = raw[code, pid, i]
            crs = 32611 if geo.centroid.x >= -120 else 32610
            g = p.to_metres(geo, crs)
            shared = sizes(g, land(geo.envelope, crs, p.STATES[code[:2]]))
            floor = us.floor(geo.centroid.y, geo.centroid.x)["floor_m"]
            uid = f"{r['source']}-{code}-{pid}-{i}"
            row = {
                "id": uid,
                "cell": k,
                "county": p.counties()[code][0],
                "code": code,
                "parcel": pid,
                "component": i,
                "source": r["source"],
                "reason": r["binding_gate"],
                "floor_m": floor,
                "contact_m": shared,
            }
            inventory.append(row)
            if floor is not None and any(
                shared[n][DISTANCES.index(TOLERANCE)] > 0 for n in AGENCIES
            ):
                print("contact", k, code, pid, i, flush=True)
                p.save(WORK / (digest(uid) + ".geo"), geo.__geo_interface__)
    p.save(WORK / "contacts.json", inventory)


def return_seeds():
    rows = []
    for src, root in (("242", a.OUT), ("250", SECOND)):
        data = read(root / "assemblies.json")
        for item in data["rows"]:
            r = item["row"]
            gate = r["binding_gate"]
            failures = [
                k for k, g in r["calibration"]["gates"].items() if g["pass"] is not True
            ]
            if gate != "intermediate":
                reason = gate or "pass"
            elif failures != ["intermediate"] or r["floor_m"] is None:
                reason = "additional_misses"
            elif r["tier"] not in ("near", "fail", "discretion"):
                reason = "other"
            else:
                reason = None
            uid = r["snowrecon_id"]
            code = uid[4:9] if src == "250" else item["audit"]["members"][0]["code"]
            row = {
                "id": uid,
                "source": src,
                "code": code,
                "cell": int(r["zone"][5:]),
                "parcel": r["parcel"],
                "tier": r["tier"],
                "binding_gate": gate,
                "excluded": reason,
            }
            rows.append(row)
            if reason:
                continue
            if src == "242":
                parts = [
                    data["parts"][f"{m['code']}:{m['parcel']}:{m['component']}"]
                    for m in item["audit"]["members"]
                ]
                components = {
                    m["parcel"]: m["component"] for m in item["audit"]["members"]
                }
            else:
                parts = [
                    data["parts"][code + ":" + pid] for pid in r["parcel"].split("+")
                ]
                components = {pid: 1 for pid in r["parcel"].split("+")}
            row["components"] = components
            p.save(
                WORK / (digest(uid) + ".geo"),
                sh.union_all([sh.geometry.shape(g) for g in parts]).__geo_interface__,
            )
    return rows


def eligible(r):
    return r["floor_m"] is not None and any(
        r["contact_m"][n][DISTANCES.index(TOLERANCE)] > 0 for n in AGENCIES
    )


def jobs():
    rows = read(WORK / "contacts.json")
    targets = [
        dict(r, mode="contact", components={r["parcel"]: r["component"]})
        for r in rows
        if eligible(r)
    ]
    targets.extend(
        dict(r, mode="return") for r in read(WORK / "returns.json") if not r["excluded"]
    )
    return sorted(
        targets, key=lambda r: 0 if r["cell"] in WEST else 1 if r["cell"] in EAST else 2
    )


def fetch():
    import snowrecon_orwa_assemblies2 as w

    p.save(WORK / "returns.json", return_seeds())
    with patch.multiple(w, WORK=WORK, FIELDS=FIELDS):
        for seed in jobs():
            guard()
            geo = sh.geometry.shape(read(WORK / (digest(seed["id"]) + ".geo")))
            print(seed["id"], flush=True)
            w.fetch(seed, geo)


def inventory(seed):
    records = defaultdict(dict)
    outlines = []
    code = seed["code"]
    for pid, geom in read(WORK / (digest(seed) + ".lots")):
        g = sh.geometry.shape(geom)
        if (
            g.geom_type not in ("Polygon", "MultiPolygon")
            or g.is_empty
            or not g.is_valid
        ):
            continue
        records[code, pid][g.wkb] = (seed["cell"], g)
        outlines.append((pid, g))
    raw, status = first.private_parts(records)
    lots = {
        pid: g for (c, pid, i), g in raw.items() if i == 1 and (c, pid, 2) not in raw
    }
    for pid, i in seed["components"].items():
        lots[pid] = raw[code, pid, i]
    base = sh.union_all([lots[pid] for pid in seed["components"]])
    if (
        base.symmetric_difference(
            sh.geometry.shape(read(WORK / (digest(seed["id"]) + ".geo")))
        ).area
        > 1e-12
    ):
        raise ValueError(seed["id"])
    return lots, outlines, status


def best_line(ds, poly):
    w = first.geometry_window(ds, [poly], pad_x=2, pad_y=2)
    dst = ds.window_transform(w)
    z = ds.read(1, window=w, masked=True).filled(np.nan)
    mask = first.geometry_mask([poly], z.shape, dst, invert=True)
    evidence = {}
    m = segment_return(z, mask, dst.a, local=poly, dst=dst, evidence=evidence)
    if not m:
        return 0, None
    return m, sh.LineString(
        (evidence["path"][:, ::-1] + 0.5) * [dst.a, dst.e] + [dst.c, dst.f]
    )


def extensions(seed, lots, measure):
    """Explore each strict improvement crossing from the base into a private lot."""
    seed = tuple(sorted(seed))
    if not asm.connected(seed, asm.connections(seed, lots)):
        raise ValueError("disconnected seed")
    queue = [(seed, [])]
    visited = {seed}
    while queue:
        group, path = queue.pop(0)
        if len(group) >= CAP:
            continue
        base = sh.union_all([lots[k] for k in group])
        before, _ = measure(group)
        for pid in sorted(lots.keys() - set(group)):
            unit = tuple(sorted((*group, pid)))
            if unit in visited:
                continue
            nxt = lots[pid]
            if not base.touches(nxt) or not any(
                asm.shared(nxt, lots[k]) >= 20 for k in group
            ):
                continue
            if base.union(nxt).geom_type != "Polygon":
                continue
            after, line = measure(unit)
            if (
                not line
                or after <= before
                or not line.intersection(nxt).length
                or not line.intersection(base).length
            ):
                continue
            if nxt.contains(sh.Point(line.coords[-1])):
                direction = "down"
            elif nxt.contains(sh.Point(line.coords[0])):
                direction = "up"
            else:
                continue
            steps = path + [
                {
                    "added": pid,
                    "direction": direction,
                    "before_m": before,
                    "after_m": after,
                    "trace": transform(mt.inverse, line).__geo_interface__,
                }
            ]
            visited.add(unit)
            yield unit, steps
            queue.append((unit, steps))


def prior():
    exact, passed = defaultdict(set), defaultdict(set)
    for root in [
        *(a.ROOT / name for name in (*a.DECKS, "central-cascades", "east-or")),
        a.OUT,
        SECOND,
    ]:
        for r in read(root / "index.json")["rows"]:
            ids = tuple(sorted(p.canonical(pid) for pid in r["parcel"].split("+")))
            exact[r["county"], ids].add(r["snowrecon_id"])
            if r["passed"]:
                for pid in ids:
                    passed[r["county"], pid].add(r["snowrecon_id"])
    for root in (a.OUT, SECOND):
        for v in read(root / "assemblies.json")["rows"]:
            r = v["row"]
            exact[
                r["county"],
                tuple(sorted(p.canonical(pid) for pid in r["parcel"].split("+"))),
            ].add(r["snowrecon_id"])
    return exact, passed


def run():
    import snowrecon_orwa_assemblies2 as w

    index = prior()
    seen = {}
    _, orid = p.existing()
    history = {}
    for seed in jobs():
        code, uid = seed["code"], seed["id"]
        county = p.counties()[code][0]
        print(uid, guard(), flush=True)
        raw, _, status = inventory(seed)
        area = sh.box(*sh.total_bounds(list(raw.values())))
        crs = 32611 if area.centroid.x >= -120 else 32610
        state = p.STATES[code[:2]]
        trees = land(area, crs, state)
        lots = {pid: p.to_metres(g, crs) for pid, g in raw.items()}
        codes = [
            c for c, (_, g) in p.counties().items() if area.buffer(0.025).intersects(g)
        ]
        missing = [t for t in mt.tiles(area.bounds) if p.dem(t).startswith("/vsicurl")]
        event = history[uid] = {
            "mode": seed["mode"],
            "cell": seed["cell"],
            "land": status,
            "range_tiles": missing,
            "extensions": [],
            "also_in": {},
        }
        with (
            patch.multiple(
                mt,
                CRS=crs,
                project=Transformer.from_crs(4326, crs, always_xy=True).transform,
                inverse=Transformer.from_crs(crs, 4326, always_xy=True).transform,
            ),
            rec.env(),
            p.terrain(area) as ds,
        ):

            @lru_cache(None)
            def measure(group, ds=ds, lots=lots):
                return best_line(ds, sh.union_all([lots[pid] for pid in group]))

            base = tuple(sorted(seed["components"]))
            event["base_return_m"] = measure(base)[0]
            roads = sweep.c.roads(area, codes)
            for group, steps in extensions(base, lots, measure):
                ident = "OW3-" + code + "-" + digest(group)[:16].upper()
                prior_ids = w.refs(index, county, group)
                if state == "OR":
                    geo = sh.union_all([raw[pid] for pid in group])
                    prior_ids += sorted(
                        i
                        for i, h in orid.items()
                        if geo.intersects(h)
                        and geo.intersection(h).area > 0.01 * min(geo.area, h.area)
                    )
                if prior_ids:
                    event["also_in"]["+".join(group)] = prior_ids
                    continue
                event["extensions"].append(ident)
                if ident in seen:
                    continue
                poly = sh.union_all([lots[pid] for pid in group])
                top, low = first.samples(ds, poly)
                road = poly.distance(roads.geometries[roads.nearest(poly)])
                r = sweep.c.belt.measure(
                    ds,
                    poly,
                    group,
                    "cell-" + str(seed["cell"]),
                    county,
                    road,
                    trees["public"],
                    trees["USFS"],
                    top - low,
                )
                r.update(
                    county=county,
                    area=county + ", " + state,
                    snowrecon_id=ident,
                    winter_status="unknown",
                )
                if abs(r["return_15_25_m"] - steps[-1]["after_m"]) > 1e-6:
                    raise ValueError("return")
                contacts_m = sizes(poly, trees)
                public = contacts_m["public"][DISTANCES.index(TOLERANCE)]
                seen[ident] = {
                    "seed": uid,
                    "steps": steps,
                    "contact_m": contacts_m,
                    "public_shared_m": public,
                    "inholding": public >= 0.75 * poly.length,
                    "boundary_m": poly.length,
                    "links": asm.connections(group, lots),
                    "public_crossed": False,
                    "tribal_crossed": False,
                    "row": r,
                    "parts": [raw[pid].__geo_interface__ for pid in group],
                }
                print(r["parcel"], r["tier"], r["return_15_25_m"], flush=True)
    p.save(WORK / "result.json", {"history": history, "rows": list(seen.values())})


AREAS = {
    "Wallowa high country": 206,
    "Wallowa Lake uplands": 225,
    "Steens": 50,
    "Grant/Baker foothills": 166,
    "Elkhorn crest": 185,
}
PIN = "3e1039bc63c60c364849ca198778e01c5ffe06ab"


def station(key):
    ghcn, elevation, values = us.observations(key)
    annual = us.annual(key)
    years = annual["years"] if annual else []
    start = min([us.sl.END - us.sl.SEASONS + 1, *years])
    seasons = []
    for year in range(start, us.sl.END + 1):
        a0, b = date(year - 1, 7, 1), date(year, 7, 1)
        days = [depth for day, depth in values.items() if a0 <= day < b]
        seasons.append(
            {
                "year": year,
                "observed": len(days),
                "expected": (b - a0).days,
                "snow_days": sum(v >= 50 for v in days),
                "used": year in years,
            }
        )
    return {
        "id": key,
        "ghcn": ghcn,
        "elev_m": elevation,
        "seasons": seasons,
        "years": years,
        "snow_days": annual["snow_days"] if annual else None,
        "missing_winters": [
            v["year"] for v in seasons if v["observed"] < v["expected"]
        ],
    }


def evidence():
    grid = read(p.OUT / "fits.json")["rows"]
    areas = []
    for name, k in AREAS.items():
        f = grid[k]
        pos = f["lat"], f["lon"]
        all_sites = [
            station(key)
            for key, (_, _, point) in sorted(us.inventory().items())
            if us.sl.distance(pos, point) <= us.CFG["radius_km"]
        ]
        used = [s for s in all_sites if s["years"]]
        fit = us.sl.fit(used)
        exact = us.floor(*pos)
        if any(f[m] != exact[m] for m in ("n", "r2", "floor_m", "se_m")):
            raise ValueError("R0 drift")
        failed = []
        if fit["n"] < 6:
            failed.append("n < 6")
        if (fit["r2"] or 0) < 0.4:
            failed.append("r² < 0.4")
        if fit["slope"] is not None and fit["slope"] <= 0:
            failed.append("non-positive slope")
        why = (
            " and ".join(failed)
            if failed
            else "the crest high mask has no private taxlot and the Baker pair failed its return"
        )
        areas.append(
            dict(
                diagnostic=True,
                area=name,
                **f,
                slope=fit["slope"],
                failed=failed,
                stations=used,
                dropped=[s for s in all_sites if not s["years"]],
                conclusion="Closed under R0 because " + why + ".",
            )
        )
    return {
        "diagnostic": True,
        "radius_km": us.CFG["radius_km"],
        "source": "pnw-sweep/fits.json",
        "years_end": us.sl.END,
        "areas": areas,
        "references": {
            "230": read(rec.CLOSE)["conclusion"],
            "250": {
                "commit": PIN,
                "North Blues / Elkhorns": read(SECOND / "report.json")["areas"][
                    "North Blues / Elkhorns"
                ],
            },
            "235": read(us.ROOT / "data/snowrecon_us_ladder_validation.json")[
                "interpretation"
            ],
        },
    }


def sensitivity(rows):
    agencies = {
        name: [
            sum(v["contact_m"][name][j] > 0 for v in rows)
            for j in range(len(DISTANCES))
        ]
        for name in (*AGENCIES, "public")
    }
    return {
        "records": len(rows),
        "seeds": sum(eligible(v) for v in rows),
        "contacts": agencies,
        "excluded": Counter(
            "unverified_floor" if v["floor_m"] is None else "no_contact"
            for v in rows
            if not eligible(v)
        ),
    }


def seeds(contacts, returns):
    def table(field, keys):
        return {
            str(key): sensitivity([r for r in contacts if r[field] == key])
            for key in keys
        }

    return {
        "tolerance_m": TOLERANCE,
        "distances_m": DISTANCES,
        "source_250": PIN,
        "regeneration_sha256": digest([contacts, returns]),
        "pool_b": sensitivity(contacts),
        "per_cell": table(
            "cell", dict.fromkeys([*WEST, *EAST, *(v["cell"] for v in contacts)])
        ),
        "per_county": table("county", sorted({v["county"] for v in contacts})),
        "by_source": {
            src: {
                "seeds": sum(r["source"] == src and not r["excluded"] for r in returns),
                "excluded": Counter(
                    r["excluded"]
                    for r in returns
                    if r["source"] == src and r["excluded"]
                ),
            }
            for src in ("242", "250")
        },
        "contacts": contacts,
        "returns": returns,
    }


def report(data):
    def group(keep):
        seeds = {k: v for k, v in data["history"].items() if keep(v)}
        ids = {uid for event in seeds.values() for uid in event["extensions"]}
        values = [v for v in data["rows"] if v["row"]["snowrecon_id"] in ids]
        rows = [v["row"] for v in values]
        also = {
            key: value
            for event in seeds.values()
            for key, value in event["also_in"].items()
        }
        return {
            "seeds": len(seeds),
            "assemblies": len(ids) + len(also),
            "routed": len(ids),
            "passes": sum(r["passed"] for r in rows),
            "distinct_pass_sites": len(sweep.swan.pass_sites(rows)),
            "tiers": Counter(r["tier"] for r in rows),
            "binding_gates": Counter(
                r["binding_gate"] for r in rows if r["binding_gate"]
            ),
            "public_shared_m": sum(v["public_shared_m"] for v in values),
            "inholding": sum(v["inholding"] for v in values),
            "prior": len(also),
            "also_in": also,
            "new_ids": [r["snowrecon_id"] for r in rows if r["tier"] != "fail"],
        }

    total = group(lambda v: True)
    outcomes = Counter()
    for event in data["history"].values():
        if event["mode"] != "return":
            continue
        tiers = {
            v["row"]["tier"]
            for v in data["rows"]
            if v["row"]["snowrecon_id"] in event["extensions"]
        }
        outcomes[
            "pass"
            if "pass" in tiers
            else "discretion"
            if "discretion" in tiers
            else "still_fail"
        ] += 1
    return {
        "totals": total,
        "by_mode": {
            mode: group(lambda v, m=mode: v["mode"] == m)
            for mode in ("contact", "return")
        },
        "areas": {
            "West Cascades": group(lambda v: v["cell"] in WEST),
            "North Blues / Elkhorns": group(lambda v: v["cell"] in EAST),
            "Other verified cells": group(lambda v: v["cell"] not in WEST + EAST),
        },
        "former_return": {k: outcomes[k] for k in ("pass", "discretion", "still_fail")},
        "conclusion": "OR/WA assembly discovery is exhausted under R0 for the tested pools and growth rule."
        if not total["new_ids"]
        else "New assemblies found.",
    }


def publish():
    from snowrecon_inputs import stamped

    OUT.mkdir(exist_ok=True)
    data = read(WORK / "result.json")
    targets = {r["id"]: r for r in jobs()}
    if set(targets) != set(data["history"]):
        raise ValueError("missing jobs")
    cards = {"rows": [], "rejected": []}
    for v in data["rows"]:
        r = v["row"]
        _, context, _ = inventory(targets[v["seed"]])
        crs = 32611 if r["lon"] >= -120 else 32610
        poly = sh.union_all(
            [p.to_metres(sh.geometry.shape(g), crs) for g in v["parts"]]
        )
        with patch.object(
            mt, "inverse", Transformer.from_crs(crs, 4326, always_xy=True).transform
        ):
            lines = sweep.swan.neighbors(
                [(pid, p.to_metres(g, crs)) for pid, g in context],
                r["parcel"].split("+"),
                poly,
            )
            cards["rejected" if r["tier"] == "fail" else "rows"].append(
                dict(
                    r,
                    parcels=v["parts"],
                    geometry=transform(mt.inverse, poly).__geo_interface__,
                    neighbors=lines,
                )
            )
    guard()
    p.save(SHEET, stamped(str(SHEET), evidence()))
    p.save(
        OUT / "seeds.json",
        seeds(read(WORK / "contacts.json"), read(WORK / "returns.json")),
    )
    p.save(
        OUT / "plan.json",
        {
            "pin": PIN,
            "completed": len(targets),
            "skipped": [],
            "source_250": {
                name: us.file_digest(SECOND / name)
                for name in (
                    "seeds.json",
                    "assemblies.json",
                    "report.json",
                    "index.json",
                )
            },
            "multi_rejects": [
                r for r in read(WORK / "rejects.json") if "+" in r["parcel"]
            ],
        },
    )
    p.save(OUT / "assemblies.json", data)
    p.save(OUT / "report.json", report(data))
    p.save(OUT / "index.json", stamped(PRODUCT, cards))


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    if any(WORK.iterdir()):
        raise RuntimeError("Use empty scratch")
    replay()
    contacts()
    fetch()
    run()
    publish()
