"""Mask-first gap recovery and new-site screening for Idaho and Wyoming."""

import sys, shutil, re
from functools import partial, lru_cache
from collections import Counter, defaultdict

import numpy as np
from affine import Affine
import shapely as sh
from shapely.ops import transform
import snowrecon_idwy_assemblies3 as prev
from snowrecon_idwy_assemblies3 import (
    first,
    wave,
    ids,
    rec,
    mt,
    c,
    us,
    read,
    digest,
    members,
    swan,
    contact,
    TOLS,
)

OUT = first.OUT.parent / "idwy-newsites"
WORK = mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/idwy-newsites/index.json"
CELLS = [31, 14, 13, 32, 66, 49, 3, 4, 5, 6, 74, 117, 122]
LAYERS = {
    "Franklin": (
        "https://services5.arcgis.com/p5Cexs4wkcaZvTjT/arcgis/rest/services/Franklin_County_Parcels/FeatureServer/0",
        "PIN_1,TAXID,LglAcres",
    ),
    "Bannock": (
        "https://services6.arcgis.com/jEWFLsriO24ArCMH/arcgis/rest/services/Parcels_GDB/FeatureServer/0",
        "PARCEL_NO,Parcel_PIN,GIS_ACRES",
    ),
    "Madison": (
        "https://madison.rexburg.org/mrgis/rest/services/Data/Parcels/MapServer/0",
        "PARCEL_ID,ASR_ACRES",
    ),
    "Owyhee": (
        "https://services1.arcgis.com/Qqv4dYPC8Vv8e3c3/arcgis/rest/services/D3_Parcels/FeatureServer/6",
        "PIN,ACRES",
    ),
}


def disk():
    free = shutil.disk_usage(mt.CACHE).free
    size = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    if free < 5 * 2**30 or size > 1.5 * 2**30:
        raise RuntimeError("Disk guard")
    return free, size


def query(county, params):
    disk()
    url, fields = LAYERS[county]
    if "outFields" in params and params["outFields"] != fields:
        raise ValueError("Fields")
    return ids.query(url, fields, "1=1", params)


def gap_fetch():
    for cell in CELLS:
        disk()
        info = ids.load(cell)
        a = np.load(ids.WORK / f"{cell}.npz")["candidate"]
        for county, (url, fields) in LAYERS.items():
            shape = ids.counties()[county][1]
            if not shape.intersects(
                sh.box(*ids.sweep.bounds(next(x for x in ids.rows() if x["cell"] == cell)))
            ):
                continue
            part = a & ids.sweep.raster([shape], a.shape, Affine(*info["affine"]))
            if not part.any():
                continue
            path = WORK / f"gap-{county}-{cell}.json"
            mt.save(path, dict(info, pixels=int(part.sum())))
            np.savez_compressed(path.with_suffix(".npz"), candidate=part)
            ids.configured(ids.sweep.acquire, WORK=WORK, FIELDS=fields, query=partial(query, county))(path)
            path.with_suffix(".npz").unlink()


SOURCES = {**prev.SOURCES, "251": prev.OUT}
pool = ids.configured(prev.pool_b, SOURCES=SOURCES, disk=disk, WORK=WORK)


def service(state, county):
    if state == "ID" and county in LAYERS:
        return LAYERS[county]
    return wave.service(state, county)


page = ids.configured(first.page, WORK=WORK)
acquire = ids.configured(first.acquire, page=page, service=service, disk=disk, OUT=OUT)
base_inventory = ids.configured(first.inventory, page=page, service=service)
result_path = ids.configured(first.result_path, WORK=WORK)


@lru_cache(None)
def reserved():
    return {k for folder in SOURCES.values() for k in read(folder / "assemblies.json")["parcels"]}


def inventory(r):
    p, a = base_inventory(r)
    return {k: v for k, v in p.items() if k not in reserved()}, a


network = ids.configured(prev.network, inventory=inventory)
networks = ids.configured(prev.networks, WORK=WORK, disk=disk, network=network)


def gap_jobs():
    jobs = []
    seen = set()
    stats = {}
    for path in sorted(WORK.glob("dnrc-gap-*.json")):
        _, _, county, cell = path.stem.split("-")
        features = first.checked(read(path)["features"], LAYERS[county][1])
        tally = stats[county + "-" + cell] = Counter(
            raw=len(features), pixels=read(WORK / f"gap-{county}-{cell}.json")["pixels"]
        )
        for f in features:
            k = str(f["properties"][LAYERS[county][1].split(",")[0]] or "").strip()
            if not re.fullmatch(rec.PATTERN, k) or not any(x.isdigit() for x in k):
                tally["missing_or_public_id"] += 1
                continue
            if k in seen or k in reserved():
                tally["duplicate_or_prior"] += 1
                continue
            p = swan.project(f["geometry"])
            if p.geom_type != "Polygon" or not p.is_valid:
                tally["geometry"] += 1
                continue
            reason = rec.exclusion(p, f["properties"], "ID")
            if reason:
                tally[reason] += 1
                continue
            r = prev.fit(p, county + ", ID")
            if not r:
                tally["missing_fit"] += 1
                lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
                fit = us.floor(lat, lon)
                candidates = sorted(
                    fit["stations"], key=lambda x: us.sl.distance((lat, lon), us.inventory()[x["id"]][2])
                )
                storm = next(
                    (us.storm(x["id"]) for x in candidates if us.storm(x["id"])["snwd"]["interval"]), None
                )
                r = dict(
                    area=county + ", ID",
                    lat=lat,
                    lon=lon,
                    station=storm["ghcn_id"] if storm else None,
                    pilot_storm_days=storm["snwd"]["interval"] if storm else None,
                    floor_m=None,
                )
            seen.add(k)
            key = "GAP18-" + digest([county, k])[:16].upper()
            r.update(
                snowrecon_id=key,
                geometry=wave.outline(p),
                zone="cell-" + cell,
                starts=[dict(id=key, parcels=[k])],
            )
            jobs.append(("gap", r))
            tally["seeds"] += 1
    rec.context.cache_clear()
    mt.save(WORK / "gaps.json", dict(jobs=jobs, stats=stats))
    print(stats, flush=True)
    return jobs


def targets():
    return read(WORK / "gaps.json")["jobs"] + sorted(read(WORK / "contact.json")["jobs"], key=prev.priority)


def extensions(ds, polys, net, starts, roads):
    @lru_cache(None)
    def height(k):
        p = polys[k]
        w = c.geometry_window(ds, [p], pad_x=1, pad_y=1)
        z = ds.read(1, window=w)
        inside = c.geometry_mask([p], z.shape, ds.window_transform(w), invert=True)
        return float(np.max(z[inside], initial=-np.inf))

    yield from prev.extensions(ds, polys, net, starts, roads)
    for s in starts:
        if s["id"] in net["skipped"]:
            continue
        seed = tuple(s["parcels"])
        if s["id"].startswith("GAP18-"):
            yield s["id"], seed, [], polys[seed[0]]
        for group in first.grow(seed, polys, net["parts"].__contains__, height):
            p = sh.union_all([polys[k] for k in group])
            if p.geom_type == "Polygon" and p.is_valid:
                yield s["id"], group, [], p


def configure(fn, **kw):
    return ids.configured(
        fn,
        WORK=WORK,
        OUT=OUT,
        PRODUCT=PRODUCT,
        disk=disk,
        inventory=inventory,
        result_path=result_path,
        outline=wave.outline,
        **kw,
    )


def growth(cached=False):
    jobs = targets()
    configure(prev.grow, extensions=extensions)([x for x in jobs if x[0] == "gap"], cached)
    configure(prev.contact_growth, extensions=extensions)([x for x in jobs if x[0] == "contact"], cached)
    configure(prev.plan)(jobs, cached)
    runs = configure(prev.graph, previous=ids.configured(prev.previous, SOURCES=SOURCES))(jobs)
    for batch in runs.values():
        for g in batch["groups"]:
            g["mode"] = batch["deck"]
            if not g["extension"]:
                g["growth"] = "single" if len(g["parcels"]) == 1 else "high"
    configure(prev.annotate)(jobs, runs)


def route(*args):
    r = first.route(*args)
    r["snowrecon_id"] = r["snowrecon_id"].replace("ASM-", "NS18-")
    return r


def run():
    def one(job):
        configure(first.run, targets=lambda: [job], route=route)()

    with first.ThreadPoolExecutor(3) as threads:
        list(threads.map(one, targets()))


def neighbors(item):
    # MapServer count and ID queries can disagree on envelope edge features.
    # Expand outward until we can verify every page against both independent counts.
    src, r = item
    if src != "gap":
        return acquire(item)
    for pad in (0, 10, 50, 100, 250, 500):
        try:
            shape = swan.project(r["geometry"]).buffer(pad)
            return acquire((src, dict(r, geometry=wave.outline(shape))))
        except ValueError as ex:
            if str(ex) != "Count mismatch" or pad == 500:
                raise


fetch = ids.configured(prev.fetch, acquire=neighbors)

SOURCE_HASH = "3679a57e2b3a2e14591597942e3ad4d1bc4d43bf7a20629430b0af86b19110f2"


def snapshots():
    return dict(
        prev.snapshots(),
        wave3=digest(
            [
                (first.identity(r), r["tier"], r["passed"])
                for r in read(prev.OUT / "assemblies.json")["rows"]
            ]
        ),
    )


def seeds():
    b = read(WORK / "contact.json")
    g = read(WORK / "gaps.json")
    cells = {}
    for i in CELLS:
        info = ids.load(i)
        a = np.load(ids.WORK / f"{i}.npz")["candidate"]
        counts = {}
        for name, spec in read(OUT / "sources.json").items():
            shape = ids.counties()[name][1]
            if not shape.intersects(
                sh.box(*ids.sweep.bounds(next(x for x in ids.rows() if x["cell"] == i)))
            ):
                continue
            count = int((a & ids.sweep.raster([shape], a.shape, Affine(*info["affine"]))).sum())
            counts[name] = dict(g["stats"].get(f"{name}-{i}", dict(pixels=count)), status=spec["status"])
        cells[str(i)] = counts
    rows = []
    for src, r in targets():
        key = first.identity(r)
        path = read(WORK / ("paths-" + key + ".json"))
        rows.append(
            dict(
                id=key,
                area=r["area"],
                deck=src,
                floor_m=r["floor_m"],
                starts=r["starts"],
                skipped=path["skipped"],
            )
        )
    d = dict(
        rows=rows,
        cells=cells,
        contact_counts=b["counts"],
        rejected=b["rows"],
        decisions=snapshots(),
        exclusions=Counter(r["excluded"] for r in b["rows"] if r["excluded"]),
    )
    mt.save(OUT / "seeds.json", dict(d, regeneration_hash=digest(d)))


def outcomes(rows):
    _, passes = ids.configured(prev.previous, SOURCES=SOURCES)()
    prior = set().union(*passes)

    def tally(records):
        return dict(
            first.tally(records),
            new_sites=sum(not prior.intersection(site) for site in first.sites(records)),
        )

    def breakdown(mode, counties):
        subset = [r for r in rows if r["mode"] == mode]
        return dict(
            tally(subset),
            counties={name: tally([r for r in subset if r["area"] == name]) for name in sorted(counties)},
            growth={
                k: tally([r for r in subset if r["growth"] == k]) for k in ("single", "high", "return")
            },
        )

    return dict(
        new_sites=tally(rows)["new_sites"],
        part1=breakdown("gap", [k + ", ID" for k in read(OUT / "sources.json")]),
        part2=breakdown("contact", read(OUT / "seeds.json")["contact_counts"]),
    )


def stamp():
    p = OUT / "index.json"
    mt.save(p, first.stamped(PRODUCT, read(p)))


def publish():
    seeds()
    configure(first.publish, targets=targets)()
    p = OUT / "report.json"
    mt.save(p, dict(read(p), **outcomes(read(OUT / "assemblies.json")["rows"])))
    stamp()


def build(cached=False):
    disk()
    configure(wave.prep)()
    gap_fetch()
    gap_jobs()
    pool()
    jobs = targets()
    fetch(jobs)
    networks(jobs)
    growth(cached)
    run()
    publish()


def check_geometry(folder=OUT):
    audit = read(folder / "assemblies.json")
    live = read(folder / "index.json")
    cards = {first.identity(r): r for r in live["rows"]}
    rec.check_geometry([dict(r, neighbors=live["contexts"][r["seed"]]) for r in cards.values()])
    parts = {k: swan.project(g) for k, g in audit["parcels"].items()}
    if parts.keys() & reserved():
        raise ValueError("Reused assembly member")
    for row in audit["rows"]:
        keys = row["parcels"]
        p = sh.union_all([parts[k] for k in keys])
        links = first.connections(keys, parts)
        x, y = mt.inverse(p.centroid.x, p.centroid.y)
        low, cap = {"single": (1, 1), "high": (2, 5), "return": (2, 8)}[row["growth"]]
        if not (
            low <= len(keys) <= cap
            and sorted(set(keys)) == keys
            and p.is_valid
            and p.geom_type == "Polygon"
            and first.connected(keys, links)
            and not row["public_crossed"]
            and not row["tribal_crossed"]
            and abs(x - row["lon"]) < 1e-8
            and abs(y - row["lat"]) < 1e-8
            and abs(p.area - row["m2"]) < 0.01
            and len(links) == len(row["links"])
            and all(
                a["left"] == b["left"] and a["right"] == b["right"] and abs(a["m"] - b["m"]) < 0.001
                for a, b in zip(links, row["links"])
            )
        ):
            raise ValueError("Geometry")
        card = cards.get(first.identity(row))
        if card and p.symmetric_difference(swan.project(card["geometry"])).area > 0.01:
            raise ValueError("Outline")


def decision(r):
    g = r["gates"]
    v = r["vert_above_snowline_m"]
    ac = g["floor"]["ski_ac"]
    values = dict(
        road_m=r["road_m"],
        steep_sustained=g["steep"]["value"],
        transport=g["transport"]["value"],
        return_15_25_m=r["return_15_25_m"],
        ski_ac_above_floor=ac,
        vert_above_floor_m=v,
        models=us.capacity(ac, v),
    )
    if r["drop"] < us.CFG["minimum_vertical_m"]:
        values["drop"] = r["drop"]
    return us.evaluate(values)


def fingerprint(live, ledger, audit, report, plan):
    # Ignore only the machine-dependent, numeric disk counters.
    report = dict(report)
    plan = dict(plan)
    for obj, k in [
        (report, "free_after"),
        (report, "free_before"),
        (report, "scratch_bytes"),
        (plan, "free_before"),
    ]:
        if type(obj.pop(k)) != int:
            raise ValueError("Disk value")
    return digest([live, ledger, audit, report, plan])


def validate(metrics=None):
    if digest(read(OUT / "sources.json")) != SOURCE_HASH:
        raise ValueError("Source change")
    live = first.payload(PRODUCT, read(OUT / "index.json"))
    ledger = read(OUT / "seeds.json")
    rows = read(OUT / "assemblies.json")["rows"]
    plan = read(OUT / "plan.json")
    report = read(OUT / "report.json")
    if (
        fingerprint(live, ledger, read(OUT / "assemblies.json"), report, plan)
        != "e23ba93b3c78a8951b8b2ccea319a35df35fbdc03063dd8285411d14a22a9cf9"
    ):
        raise ValueError("Unreviewed payload")
    if ledger.pop("regeneration_hash") != digest(ledger) or ledger["decisions"] != snapshots():
        raise ValueError("Seed drift")
    seeds_by_id = {s["id"]: s for s in ledger["rows"]}
    by_id = {first.identity(r): r for r in rows}
    if (
        report["totals"] != first.tally(rows)
        or any(report[k] != v for k, v in outcomes(rows).items())
        or len(by_id) != len(rows)
        or len({members(r) for r in rows}) != len(rows)
        or report["sites"] != first.sites(rows)
        or report["sites"] != first.sites(live["rows"])
        or report["published"] != len(live["rows"])
        or plan["free_before"] < 5 * 2**30
        or report["scratch_bytes"] > 1.5 * 2**30
    ):
        raise ValueError("Totals")
    for r in rows:
        result = decision(r)
        if (
            any(result[k] != r[k] for k in ("tier", "binding_gate", "gates"))
            or r["passed"] != (r["tier"] == "pass")
            or r["area"][-2:] not in ("ID", "WY")
            or r["floor_m"] != seeds_by_id[r["seed"]]["floor_m"]
            or r["usfs_shared_m"] != r["sensitivity"]["10"]
            or r["floor_m"] is None
            and r["tier"] in ("pass", "discretion")
        ):
            raise ValueError("Decision")
    for card in live["rows"]:
        if metrics:
            metrics(card)
        expected = by_id[first.identity(card)]
        check = dict(card, calibration=card["calibration"].copy())
        us.apply(check)
        if (
            check != card
            or expected["gates"] != card["calibration"]["gates"]
            or any(card[k] != expected[k] for k in card.keys() & expected.keys() - {"gates"})
        ):
            raise ValueError("Card")
    check_geometry()


if __name__ == "__main__":
    if sys.argv[1:] in (["build"], ["build", "--cached-only"]):
        build("--cached-only" in sys.argv)
    elif sys.argv[1:] != ["check"]:
        raise SystemExit("Specify build or check")
    validate()
