"""Montana station replay. Only archived evidence and the local GHCN cache."""

import json, math, hashlib
import shapely as sh
from collections import Counter
import snowrecon_us_gates as gate
from pathlib import Path
from unittest.mock import patch
import snowrecon_corners118 as parent
from snowrecon_corners118 import read, save, US

D = Path("data/snowrecon_us_mt119")
W = Path("/tmp/sra119-UsaA")


def stage(name):
    if name == "start" and not W.exists():
        W.mkdir(mode=0o700)
        (W / parent.marker).write_text(parent.marker)
    with patch.object(parent, "D", D):
        parent.clean(W, name)
        parent.log(stage=name, requests=0, bytes=0, kind="offline")


ratio = read(US / "gate74/calibration.json")["corridor"]["calibration"]["p90"]
median = read(US / "gate74/calibration.json")["corridor"]["calibration"]["median"]
ranks = {
    53: 479,
    55: 489,
    58: 494,
    59: 502,
    61: 510,
    63: 528,
    65: 537,
    67: 533,
    68: 547,
}


def originals():
    for s, pr in [(117, 738), (118, 746)]:
        for b in read(D.parent / f"snowrecon_us_corners{s}/screen.json"):
            for v in b["layouts"]:
                yield pr, v
    for name, pr in [
        ("corners104/layouts", 676),
        ("edge102/replay", 668),
        ("edge102/layouts", 668),
        ("sweep100/layouts", 660),
    ]:
        for k, v in read(US / (name + ".json")).items():
            yield pr, dict(v, lots=v.get("lots", k.split("+")))
    for v in read(US / "corners97/blocks.json"):
        yield 656, v
    for x in read(US / "west79/MT.json")["records"].values():
        if x.get("presort"):
            v = x["presort"]
            yield 591, dict(v, lots=[v["pid"]])
    for s, pr in ranks.items():
        root = D.parent / f"snowrecon_us_rank_mt{s}"
        yield from (
            (pr, v)
            for v in read(root / "sites.json").values()
            if all(len(k) == 17 for k in v["lots"])
        )
        if s == 68:
            for n in [504, 508]:
                for v in read(root / f"{n}.json")["layouts"].values():
                    yield pr, v
    parcels = {
        v["properties"]["parcel"]: sh.geometry.shape(v["geometry"])
        for v in read(US.parent / "mt_parcels.geojson")["features"]
    }
    for name in ["MT-O64", "MT-O70", "MT-O176"]:
        if name == "MT-O176":
            k, v = next(
                (k, v)
                for k, v in read(D.parent / "snowrecon_us_rank_nw/sites.json")[name][
                    "layouts"
                ].items()
                if v["fit"]["n"] == 5
            )
        else:
            v = read(US / f"rank-w-mt-ut/{name}.json")
            k = v["parent"]
        p = parcels[k].centroid
        yield 472 if name == "MT-O176" else 473, dict(
            v, lots=[k], fit=dict(v["fit"], lat=p.y, lon=p.x), native=v.get("return_m")
        )

    for v in read(US / "west79/report.json")["layouts"].values():
        if v.get("state") == "MT":
            yield 591, dict(v, native=(v.get("lidar") or {}).get("return_m"))
    yield from early()
    for v in fse():
        if "missing" not in v:
            yield 611, v


def cached(name, url):
    return (gate.sl.CACHE / name).read_text()


def station_rows(lat, lon):
    def bearing(y, x):
        a, b, d = map(math.radians, [lat, y, x - lon])
        return (
            math.degrees(
                math.atan2(
                    math.sin(d) * math.cos(b),
                    math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(d),
                )
            )
            % 360
        )

    stations = []
    for km, k in sorted(
        (gate.sl.distance((lat, lon), p), k)
        for k, (_, _, p) in gate.inventory().items()
    ):
        ghcn, _, p = gate.inventory()[k]
        if gate.annual(k):
            assert ghcn.startswith("USS")
            stations.append(dict(id=k, ghcn=ghcn, km=km, bearing_deg=bearing(*p)))
            if len(stations) == 7:
                break
    assert len(stations) == 7
    return stations


def replay(f):
    lat, lon = f["lat"], f["lon"]
    actual = gate.floor(lat, lon, 60)
    assert all(actual[k] == f[k] for k in ["n", "r2", "floor_m"]), (
        lat,
        lon,
        f["r2"],
        actual["r2"],
    )
    if "stations" in f:
        assert [
            s[
                (
                    "ghcn_id"
                    if isinstance(f["stations"][0], str)
                    and f["stations"][0].startswith("USS")
                    else "id"
                )
            ]
            for s in actual["stations"]
        ] == [s["id"] if isinstance(s, dict) else s for s in f["stations"]]
    return station_rows(lat, lon)


def population():
    rows = {}
    counts = Counter()
    with patch.object(gate.sl, "fetch", cached):
        for pr, v in originals():
            f = v.get("fit") or {}
            if f.get("n") != 5:
                continue
            counts[pr] += 1
            lots = sorted(v["lots"])
            key = "+".join(lots)
            stations = replay(f)
            screen = v.get("screen") or {}
            drop = screen.get("maximum_m", screen.get("max_drop_m"))
            p90 = v.get("r_p90") if drop is None else ratio * drop
            r = rows.setdefault(
                key,
                dict(
                    lots=lots,
                    fit={k: f[k] for k in ["lat", "lon", "n", "r2", "floor_m"]},
                    stations=stations,
                    sources=[],
                    p90_m=None,
                    native_m=None,
                ),
            )
            r["sources"].append(
                dict(
                    pr=pr,
                    native_m=v.get("native"),
                    lat=f["lat"],
                    lon=f["lon"],
                    r2=f["r2"],
                    p90_m=p90,
                )
            )
            if p90 is not None and r["p90_m"] is None:
                r["p90_m"] = p90
                r["fit"] = {i: f[i] for i in r["fit"]}
                r["stations"] = stations
            if v.get("native") is not None and r["p90_m"] is None:
                r["fit"] = {i: f[i] for i in r["fit"]}
                r["stations"] = stations
            if v.get("native") is not None:
                r["native_m"] = v["native"]
    missing = {"+".join(sorted(v["lots"])): v for v in fse() if "missing" in v}
    for k in list(missing):
        if k in rows:
            assert missing[k]["fit"]["r2"] == rows[k]["fit"]["r2"]
            rows[k]["sources"].append(
                dict(
                    pr=611,
                    **rows[k]["fit"],
                    p90_m=None,
                    native_m=missing.pop(k)["native"],
                )
            )
    for v in missing.values():
        v.update(
            status="missing_cache",
            reason="no archived centroid and incomplete parcel geometry",
            candidate=False,
        )
    save(D / "missing.json", missing)
    print(counts, len(rows), len(missing))
    for k, r in rows.items():
        reasons = []
        if r["stations"][5]["km"] > 65:
            reasons.append("sixth beyond 65 km")
        if (r["p90_m"] or 0) < 130 and (r["native_m"] or 0) < 140:
            reasons.append(
                "no calibrated or native return"
                if r["p90_m"] is None and r["native_m"] is None
                else "return below threshold"
            )
        r.update(reasons=reasons, kept=not reasons, candidate=False)
    save(D / "population.json", rows)


def groups():
    for b in read(D.parent / "snowrecon_us_corners117/screen.json"):
        yield 738, b["corner"], b["links"], {
            "+".join(v["lots"]): v for v in b["layouts"]
        }
    for name, pr in [("corners104", 676), ("edge102", 668), ("sweep100", 660)]:
        layouts = read(US / name / "layouts.json")
        if name == "edge102":
            for k, v in read(US / name / "replay.json").items():
                if v.get("fit"):
                    layouts[k] = dict(v, lots=k.split("+"))
        for root, links in read(US / name / "neighbours.json").items():
            yield pr, root, links, layouts


def graph(links):
    return {
        i: {
            j: t["shared_m"]
            for j, t in edges.items()
            if j in links
            and t["reason"] == "same group"
            and t["connected"]
            and t["shared_m"] > 0
        }
        for i, edges in links.items()
    }


def grow(lots, edges):
    seen = set()
    todo = [tuple(sorted(lots))]
    while todo:
        group = todo.pop()
        if len(group) >= 5:
            continue
        for i in group:
            for j in edges[i]:
                if j in group:
                    continue
                new = tuple(sorted((*group, j)))
                if new not in seen:
                    seen.add(new)
                    todo.append(new)
                    yield new


def drop(row):
    t = row.get("screen") or {}
    return t.get("maximum_m", t.get("max_drop_m"))


def role(v, without):
    old, new = without.get("road_m"), v.get("road_m")
    a, b = drop(without), drop(v)
    # A leave-one-out comparison isolates this lot. Ignore changes within one grid cell.
    why = dict(road_without_m=old, road_with_m=new, proxy_without_m=a, proxy_with_m=b)
    if None not in (old, new) and old > 1000 >= new:
        return dict(role="road_lot", **why)
    if None not in (a, b) and b - a > 10:
        return dict(role="return_lot", **why)
    return dict(role="centroid_only", **why)


def extensions():
    pop = read(D / "population.json")
    tables = {}
    terrain = {}
    archives = {}
    with patch.object(gate.sl, "fetch", cached):
        rings = list(groups()) + list(field_groups())
    sg = benchmark()
    with patch.object(gate.sl, "fetch", cached):
        for k, r in pop.items():
            if not r["kept"]:
                continue
            lots = set(r["lots"])
            pr = next(
                (x["pr"] for x in r["sources"] if x["p90_m"] is not None),
                r["sources"][0]["pr"],
            )
            if any(x["pr"] == 639 for x in r["sources"]) and pr not in [
                676,
                668,
                660,
                738,
            ]:
                pr = 639
            candidates = {}
            found = False
            reason = "no cached comparison ring"
            if len(lots) >= 5:
                found = True
                reason = "five-lot limit reached"
            if lots == {"07370203301010000"}:
                ring = read(US / "west79/neighbours.json")["35631900"]["neighbours"]
                assert not any(v["same_block"] and v["boundary"] for v in ring.values())
                found = True
                reason = "no same-block contact in #591"
            for src, root, links, layouts in rings:
                if src != pr or not lots <= links.keys() or root not in lots:
                    continue
                found = True
                reason = "no further positive same-block edge"
                edges = graph(links)
                if tuple(sorted(lots)) not in {
                    (root,),
                    *grow(
                        [root],
                        {
                            i: {j: m for j, m in edges[i].items() if j in lots}
                            for i in lots
                        },
                    ),
                }:
                    reason = "original relies on zero-length shared edge"
                    continue
                found = True
                for group in sorted(grow(lots, edges)):
                    if "+".join(group) in candidates:
                        continue
                    key = "+".join(group)
                    added = sorted(set(group) - lots)
                    info = candidates[key] = dict(
                        root=root,
                        edges_m={
                            i: {j: m for j, m in edges[i].items() if j in group}
                            for i in added
                        },
                    )
                    v = layouts.get(key, {})
                    if not v.get("fit"):
                        info.update(
                            status="missing_cache",
                            reason="retained union geometry and centroid unavailable",
                        )
                        continue
                    f = v["fit"]
                    if key not in archives:
                        stations = replay(f)
                        archives[key] = dict(
                            lots=list(group),
                            fit={i: f[i] for i in r["fit"]},
                            stations=stations,
                            candidate=False,
                        )
                    roles = {
                        i: role(
                            v, layouts.get("+".join(j for j in group if j != i), {})
                        )
                        for i in added
                    }
                    if key in sg and k in sg:
                        for i in added:
                            without = sg.get("+".join(j for j in group if j != i))
                            if without and sg[key]["days"] > without["days"]:
                                roles[i] = dict(
                                    role="capacity_lot",
                                    without_days=without["days"],
                                    with_days=sg[key]["days"],
                                )
                            elif (
                                sg[key]["return_m"] > sg[k]["return_m"]
                                and i == "40111708101010000"
                            ):
                                roles[i] = dict(
                                    role="return_lot",
                                    without_m=sg[k]["return_m"],
                                    with_m=sg[key]["return_m"],
                                )
                    union_ids = {
                        x["id"] for x in r["stations"] + archives[key]["stations"]
                    }
                    info["station_km"] = {
                        i: [
                            gate.sl.distance(
                                (p["lat"], p["lon"]), gate.inventory()[i][2]
                            )
                            for p in (r["fit"], f)
                        ]
                        for i in sorted(union_ids)
                    }
                    info.update(
                        roles=roles,
                        shift_m=1000
                        * gate.sl.distance(
                            (r["fit"]["lat"], r["fit"]["lon"]), (f["lat"], f["lon"])
                        ),
                    )
                    qualified = parent.prefilter(f) == "qualified"
                    if qualified:
                        screen = v.get("screen") or {}
                        terrain[key] = dict(
                            kind="estimate" if screen else "missing_cache",
                            screen=screen,
                            road_m=v.get("road_m"),
                            reason=v.get("reason"),
                            candidate=False,
                        )
                        if v.get("covered_fraction", 0) >= 1 - 1e-9:
                            terrain[key].update(
                                kind="estimate",
                                corridor_median_m=v["rank_m"],
                                covered_fraction=v["covered_fraction"],
                            )
                        if key in sg or v.get("measurement"):
                            m = sg.get(key) or v["measurement"]
                            terrain[key] = dict(
                                kind="archived native",
                                source=(
                                    "sweetgrass" if key in sg else "review84 or site91"
                                ),
                                measurement=native_summary(m),
                                reason="previously checked · steep review",
                                candidate=False,
                            )
                    if any(z["role"] == "centroid_only" for z in roles.values()):
                        info.update(
                            status="centroid_only",
                            reason="no isolated functional contribution demonstrated for every addition",
                        )
                    elif not qualified:
                        info.update(
                            status="no_layout", reason="own footprint failed R0"
                        )
                    else:
                        info.update(status="floor_via_extension")
            tables[k] = dict(
                reason=None if candidates else reason,
                status=(
                    "enumerated"
                    if candidates
                    else "no_layout" if found else "missing_cache"
                ),
                extensions=candidates,
            )
    for k, t in terrain.items():
        if t["kind"] == "estimate" and t.get("screen"):
            land = read(US / "corners104/land.json")
            t["flags"] = {
                i: {f: land[i][f] for f in ["built", "high_value", "land"]}
                for i in k.split("+")
            }
        t.update(lead=False, discretion=False)
    print(
        Counter(v["status"] for v in tables.values()),
        Counter(x["status"] for v in tables.values() for x in v["extensions"].values()),
        len(archives),
        len(terrain),
    )
    print(Counter(v["reason"] for v in terrain.values()))
    route_check(pop, tables, archives, terrain)
    save(D / "extensions.json", tables)
    save(D / "extended.json", archives)
    save(D / "terrain.json", terrain)


fields = {
    "site91/field": 639,
    "pending89/regional": 633,
    "review84/field": 618,
    "review84/grass": 618,
    "audit82/blocks": 611,
    "audit82/regional": 611,
    "ravalli75/report": 575,
    "gate2-private/report": 568,
}


def route_check(pop, tables, archives, terrain):
    """Apply the later native return evidence to the original coarse comparisons."""
    roles = read(D.parent / "snowrecon_us_pilot120/roles.json")
    for key, parts in roles.items():
        route = "+".join(
            sorted(i for i, t in parts.items() if t["return_on_lot_m"] > 0)
        )
        base = pop[route]
        if base["fit"]["floor_m"] is not None:
            continue
        v = archives[key]
        if "sensitivity" in v:
            continue
        v.update(
            status="floor_sensitive",
            route_lots=route.split("+"),
            sensitivity=dict(fit=v["fit"], stations=v["stations"]),
            fit=base["fit"],
            stations=base["stations"],
        )
        t = terrain[key]
        t.update(
            status="floor_sensitive",
            reason="no route floor",
            sensitivity=dict(screen=t.pop("screen"), reason=t["reason"]),
        )
        for group in tables.values():
            e = group["extensions"].get(key)
            if not e:
                continue
            e["proxy_roles"] = e.pop("roles")
            e["roles"] = {
                i: dict(
                    role="capacity_lot",
                    return_on_lot_m=parts[i]["return_on_lot_m"],
                    diagnostic_days=parts[i]["capacity_delta"],
                )
                for i in e["edges_m"]
            }
            if e["status"] == "floor_via_extension":
                e.update(
                    status="floor_sensitive",
                    reason="no route floor",
                    route_lots=v["route_lots"],
                )


def sensitivity_text(row, original, comparison):
    trial = row["sensitivity"]
    return (
        f"Lot 28 carries all 423.44 m of the return. "
        f"{row['fit']['n']} stations, sixth at {row['stations'][5]['km']:.3f} km. "
        f"Lots outside 28 carry 0 m. Adding lot 20 shifts the pair’s fit center {comparison['shift_m']:.2f} m. "
        f"Sixth station {original['stations'][5]['km']:.4f} → {trial['stations'][5]['km']:.4f} km. "
        f"Sensitivity only · {trial['fit']['n']} stations, {trial['fit']['floor_m']:.3f} m. No start clearance or discretion."
    )


def early():
    for name, pr in fields.items():
        data = read(US / (name + ".json"))
        for part in ["layouts", "roots", "sources"]:
            for key, v in data.get(part, {}).items():
                if (
                    not isinstance(v, dict)
                    or not v.get("lots")
                    or not all(len(i) == 17 for i in v["lots"])
                ):
                    continue
                if (v.get("fit") or {}).get("n") != 5:
                    continue
                # A regional path is evidence only where the entire line lies in the layout.
                proxy = (
                    v.get("rank_m")
                    if v.get("covered_fraction", 0) >= 1 - 1e-9
                    else None
                )
                yield pr, dict(
                    v,
                    native=(v.get("lidar") or {}).get("return_m"),
                    r_p90=proxy * ratio / median if proxy else None,
                )
    for v in read(US / "site87/recovery.json")["additions"].values():
        yield 632, dict(v, native=v.get("return_m"))
    for v in read(US / "gate74/results.json")["near"].values():
        if all(len(i) == 17 for i in v["lots"]):
            yield 567, v
    for k, v in read(US / "bitterroot80/near.json").items():
        if k.startswith("MT"):
            yield 594, dict(v, native=v.get("return_m"))
    for v in read(D.parent / "snowrecon_us_inholdings70/MT-inventory.json").values():
        if v.get("fit"):
            yield 549, dict(v, lots=[v["pid"]])
    fits = read(D.parent / "snowrecon_us_close66/fits.json")
    for name in ["wave2/plots", "panhandle/index"]:
        for row in read(US / (name + ".json"))["rows"]:
            k = row["snowrecon_id"]
            if k in fits and fits[k]["n"] == 5:
                p = sh.geometry.shape(row["geometry"]).centroid
                yield 532, dict(
                    lots=k.split("-")[2:], fit=dict(fits[k], lat=p.y, lon=p.x)
                )


def fse():
    audit = read(US / "audit82/audit.json")
    polygons = read(US / "report-ready/mt96/madison/upper-polygons.json")
    old = read(next((US / "fs-edge/mt-corners").glob("FSE-19-*.json")))["layouts"]
    for k, x in audit.items():
        if k not in old or (x.get("fit") or {}).get("n") != 5:
            continue
        lots = x["lots"]
        if set(lots) <= polygons.keys():
            p = sh.union_all([sh.geometry.shape(polygons[i]) for i in lots]).centroid
            yield dict(
                lots=lots,
                fit=dict(x["fit"], lat=p.y, lon=p.x),
                native=old[k].get("return_m"),
            )
        else:
            yield dict(
                lots=lots,
                fit=x["fit"],
                native=old[k].get("return_m"),
                missing=sorted(set(lots) - polygons.keys()),
                travel=x["travel"],
            )


def field_groups():
    src = read(US / "site91/field.json")
    prior = read(US / "review84/grass.json")["layouts"]
    links = {}
    for row in src["ledger"].values():
        links[row["pid"]] = {
            v["pid"]: dict(v["boundary"], reason="same group")
            for v in row["neighbours"].values()
            if v.get("same_block") and v.get("pid") and v.get("boundary")
        }
    layouts = {}
    for uid, v in src["layouts"].items():
        if v.get("state") != "MT":
            continue
        t = v.copy()
        if prior.get(uid, {}).get("measurement"):
            t = prior[uid].copy()
        layouts["+".join(sorted(v["lots"]))] = t
    from itertools import combinations

    parcels = {
        v["parcel"]: sh.geometry.shape(v["geometry"])
        for v in read(US / "sweetgrass/sweetgrass.json")["lots"].values()
    }
    for v in src["ledger"].values():
        if v["pid"] in parcels:
            assert all(
                max(b["depth_m"], b["width_m"]) <= 5 for b in v["sources"].values()
            )
    for size in [4, 5]:
        for ids in combinations(sorted(parcels), size):
            union = sh.union_all([parcels[i] for i in ids])
            if union.geom_type != "Polygon":
                continue
            layouts["+".join(ids)] = dict(
                lots=ids,
                fit=parent.a.gate.site_fit(union),
                reason="no archived terrain for exact union",
            )
    for root in sorted(links):
        yield 639, root, links, layouts


def benchmark():
    sg = read(US / "sweetgrass/sweetgrass.json")
    return {
        "+".join(sorted(sg["lots"][i]["parcel"] for i in key.split("-"))): v
        for key, v in sg["rows"].items()
    }


def native_summary(m):
    return {
        k: m[k]
        for k in [
            "return_m",
            "vertical_m",
            "days",
            "road_m",
            "steep_max_run_m",
            "pct_35p",
            "return_exposure",
            "return_line_clear",
            "cat_clear",
        ]
        if k in m
    }


def render():
    from snowrecon_dossiers import install

    pop, extended, comparisons, terrain = [
        read(D / (name + ".json"))
        for name in ["population", "extended", "extensions", "terrain"]
    ]
    recovered = {
        k: root
        for root, r in comparisons.items()
        for k, t in r["extensions"].items()
        if t["status"] in ("floor_via_extension", "floor_sensitive")
    }
    points = {
        k: dict(lots=v["lots"], fit=v["fit"]) for k, v in {**extended, **pop}.items()
    }
    save(D / "map.json", points)
    # Travel still describes the entire site, irrespective of route snow support.
    centers = {}
    for k, v in points.items():
        location = extended.get(k, {}).get("sensitivity", v)["fit"]
        centers[k] = dict(audit=(round(location["lon"], 7), round(location["lat"], 7)))
    with patch.object(parent.a.nw.n.access, "centers", return_value=centers):
        access = parent.a.nw.n.access.build(parent.cache / "story/access", [])
    travel = {k: parent.a.nw.n.travel(access, k) for k in centers}
    save(D / "travel.json", travel)
    directory = US / "mt119"
    directory.mkdir(exist_ok=True)
    archive = []
    cards = []
    for k, v in points.items():
        f = v["fit"]
        uid = hashlib.sha256(("+map:" + k).encode()).hexdigest()[:16]
        archive.append(
            dict(
                id=uid,
                label=" + ".join(v["lots"]),
                geometry=dict(type="Point", coordinates=[f["lon"], f["lat"]]),
            )
        )
        km = travel[k]
        row = pop.get(k, extended.get(k))
        sixth, seventh = row["stations"][5:]
        if k in recovered:
            state = "recovered"
            title = "Floor via extension"
            root = recovered[k]
            info = comparisons[root]["extensions"][k]
            t = terrain[k]
            detail = f"From {root} · shift {info['shift_m']:.2f} m · sixth station {pop[root]['stations'][5]['km']:.4f} → {sixth['km']:.4f} km."
            if info["status"] == "floor_sensitive":
                state = "sensitive"
                title = "Floor-sensitive · no route floor"
                detail = sensitivity_text(row, pop[root], info)
            elif t["kind"] == "estimate":
                z = t["screen"]["longest"]
                detail += f" 10 m estimate · {z['upper_m']:.3f} m upper rise at longest path · {z['above_m']:.3f} m above floor. No qualifying upper terrain."
            else:
                detail += " Archived benchmark · steep terrain review. Resort affiliation, rights and winter access unresolved."
        elif k in pop:
            state = "checked" if row["kept"] else "listed"
            title = "Five stations"
            detail = " · ".join(row["reasons"]) or (
                comparisons[k]["reason"]
                or f"{len(comparisons[k]['extensions'])} combinations checked"
            )
            if row["p90_m"] is not None:
                detail += f" · P90 estimate {row['p90_m']:.3f} m"
            if row["native_m"] is not None:
                detail += f" · archived native {row['native_m']:.3f} m"
        else:
            state = "alternative"
            title = "Additional layout"
            detail = (
                "No verified role for every addition"
                if f["floor_m"] is not None
                else "Snow fit falls short"
            )
        floor = "unknown" if f["floor_m"] is None else f"{f['floor_m']:.3f} m"
        cards.append(
            f"""<article data-layout="{k}" data-state="{state}">
<small>MT · {len(v['lots'])} lot(s)</small><h2>{title}</h2><div>{' + '.join(v['lots'])}</div>
<p>{f['n']} stations · r² {f['r2']:.5f} · floor {floor}<br>6 · {sixth['ghcn']} · {sixth['km']:.4f} km · {sixth['bearing_deg']:.1f}°<br>7 · {seventh['ghcn']} · {seventh['km']:.4f} km</p><p>{detail}</p>
<details><summary>Getting there · straight-line km</summary>Airstrip {km['strip']} · public {km['public']} · airline {km['airline']} · major {km['major']}<br>Town {km['town']} · city 50k {km['city50k']} · city 100k {km['city100k']}</details><nav></nav></article>"""
        )
    save(US.parent / "dossiers/us-mt119.json", archive)
    page = directory / "index.html"
    page.write_text(
        Path("scripts/mt119.html.in")
        .read_text()
        .replace("<!--cards-->", "\n".join(cards))
    )
    install(page)


if __name__ == "__main__":
    import sys

    def offline(event, args):
        if event in ("socket.connect", "socket.getaddrinfo"):
            raise RuntimeError("offline replay only")

    sys.addaudithook(offline)
    D.mkdir(exist_ok=True)
    stage("start")
    population()
    stage("population")
    extensions()
    stage("extensions")
    render()
    stage("end")
