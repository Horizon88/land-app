"""Run 93. Resume only Run 90's deferred outlines, without publishing to any live deck."""
import argparse
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

import snowrecon_g02_22_search as old
from snowrecon_g02_22_search import b, bst, c, grid, inputs, preview
import snowrecon_hb_discretion as discretion
from snowrecon_bst_publish import return_outline
from snowrecon_tbar_decision import efficiency

GROUPS = {"otaru": ("小樽市", "古平町"), "kiroro-side": ("赤井川村", "余市町", "仁木町"),
          "niseko-registry": ("京極町", "倶知安町", "喜茂別町")}
CAPS = {"otaru": (120, 1500), "kiroro-side": (120, 1500), "niseko-registry": (80, 1000)}
REPORT = inputs.ROOT / inputs.RESUME
PACKET = inputs.ROOT / inputs.RESUME_PACKET
DISCRETION = "docs/snowrecon_discretion.json"
REVISION = "be38ba1e141e8065d9689fdd871218989ff5a6f1"
DISC_SHA = "891163c1cff1ef8f9be95cadc301629a784e7c6e32576fe50426655f493fbc7b"
DEPS = inputs.dependencies(inputs.RESUME)
# The packet is generated alongside the report, then stamped into it.
SOURCES = tuple(path for path in DEPS if path != inputs.RESUME_PACKET)


def exclusions():
    path = inputs.ROOT / DISCRETION
    if path.exists():
        raw = path.read_bytes()
    else:
        # A fresh clone may not have the pre-merge Run 92 commit locally.
        result = subprocess.run(["git", "show", REVISION + ":" + DISCRETION], cwd=inputs.ROOT,
                                capture_output=True)
        raw = result.stdout if result.returncode == 0 else subprocess.check_output([
            "curl", "-fsSL", "--retry", "2", "--max-time", "90",
            f"https://raw.githubusercontent.com/Horizon88/land-app/{REVISION}/{DISCRETION}"])
    if hashlib.sha256(raw).hexdigest() != DISC_SHA:
        raise ValueError("review the changed Run 92 exclusions")
    used = set()
    for row in json.loads(raw)["records"]:
        if row["tier"] == "discretion":
            used.update(bst.parcel_keys(row["town"], row["lots"]))
    for row in inputs.cached_payload(inputs.CURRENT_SEARCH)["sites"]:
        used.update(bst.parcel_keys(row["town"], row["lots"]))
    for card in inputs.cached_payload(inputs.DECISIONS)["cards"]:
        used.update(bst.parcel_keys(card["municipality"], card["map"]["parcels"]))
    return used


def scope(group):
    previous = inputs.cached_payload(inputs.CURRENT_SEARCH)["groups"]
    return {name: old.result_town(previous, name) for name in GROUPS[group]}


def limits(town):
    return {(r["stage"], r["outline"]): i for i, r in enumerate(town["trials"]) if r["gate"] == "limit"}


def priority(row):
    # All eight towns share one floor. Descending depth is descending margin.
    cm = row["priority_cm"]
    return (-(cm if cm is not None else -1), min(row["km"].values()), -row["coarse_m"],
            row["outline"], row["stage"])


def coarse(g):
    z, mask, _, source, _, inverse, _ = b.terrain.elevation_grid(g, stitch=b.scan.mosaic, allow_voids=True)
    ok = mask & np.isfinite(z)
    if not ok.any():
        return None, 0, source
    y, x = np.unravel_index(np.argmin(np.where(ok, z, np.inf)), z.shape)
    lon, lat = inverse(np.array([[x+.5, y+.5]]))[0]
    return b.climate.mesh_code(lat, lon), float(np.ptp(z[ok])), source


def restore_trim(town, index, studies, rows, roads, budget):
    # One Kimobetsu chain stopped mid-expansion. Replay its parent once for
    # the corridor mask, verify the DEM hash, then skip every completed trim.
    trials = town["trials"]
    j = index - 1
    while trials[j]["stage"] == "component_trim":
        j -= 1
    parent = trials[j]
    item, = [v for v in studies if c.digest(v[2]) == parent["outline"]]
    _, ids, geom = item[:3]
    metrics, info = c.measure(geom, budget, graded=True)
    if parent["gate"] != "corridor" or metrics["dem1a_sha256"] != parent["dem1a_sha256"]:
        raise ValueError("cannot reconstruct trim parent")
    chain = c.trims([rows[i][0] for i in ids], roads, c.corridor(geom, info), b.core.local_crs(geom))
    for ordinal, subset in enumerate(chain, j+1):
        base = [rows[ids[i]] for i in subset]
        if c.digest(sh.union_all([r[0] for r in base])) != trials[ordinal]["outline"]:
            raise ValueError("changed trim sequence")
        if ordinal == index:
            return base
    raise ValueError("missing trim")


def resolve(name, previous, rows, studies, paths, indices, budget):
    pending = limits(previous)
    bases = {}
    for _, ids, g, *_ in studies:
        bases["component", c.digest(g)] = [rows[i] for i in ids]
    for path in paths:
        base = [rows[i] for i in path]
        bases["bst", c.digest(sh.union_all([p[0] for p in base]))] = base
    for key, i in pending.items():
        if key[0] == "component_trim":
            bases[key] = restore_trim(previous, i, studies, rows, indices[-1], budget)
        base = bases[key]
        geom = sh.union_all([p[0] for p in base])
        cell, relief, source = coarse(geom)
        yield dict(town=name, index=i, stage=key[0], outline=key[1], km=previous["trials"][i]["km"],
                   priority_cell=cell, coarse_m=relief, coarse_source=source), base


def exception(metrics):
    """Screen terrain only. A shortfall is not eligible until the card audit."""
    fields = discretion.terrain(dict(metrics, return_mode="natural"))
    result = discretion.review(fields, floor=None, other_gates=None)
    if result and result["tier"] == "unverified" and all(v is not None for v, _ in fields.values()):
        return "natural", result["misses"][0]


def classification(metrics, floor, natural, fits, miss, registry):
    if not miss:
        return "conditional" if floor == "pass" else "unverified"
    result = discretion.review(discretion.terrain(dict(metrics, return_mode="natural")),
                               floor=floor, other_gates=natural and fits and not registry)
    if not result or result["misses"] != [miss] or result["tier"] == "fail":
        return None
    return result["tier"]


def construction(name, base, geom, indices, review, budget, mode):
    """Continue a single terrain miss only after BST cleared access and current snow."""
    metrics = review["metrics"]
    if metrics["sustained_1a"] or metrics["coverage_ratio"] != 1:
        return None, "steep"
    ev = {}
    # Recreate the same reference grid for the cat and lift without another MSR.
    crs = b.core.local_crs(geom)
    raw, src, *_ = b.lidar.surface(geom)
    z, dst, inside = b.lidar.resample(geom, raw, src, 3)
    if not b.lidar.diagnose(z, inside, 3, evidence=ev)[0]:
        return None, "coverage"
    ev.update(grid=z, dst=dst, inside=inside)
    if mode == "graded":
        b.lidar.graded_multi(geom, graded_within=geom, evidence=ev)
        if not all(k in ev and geom.covers(sh.geometry.shape(ev[k]["geometry"]))
                   for k in ("return_track", "graded_5m_track")):
            return None, "track"
    y, x = np.unravel_index(np.argmax(np.where(inside, z, -np.inf)), z.shape)
    top = list(b.core.transformer(crs, 4326)(*(dst * (x+.5, y+.5))))
    distance, road = b.access(review["low"], indices[4])
    if not budget.reserve(c.tiles(bst.cat_window(road, top, crs)), 0):
        return None, "limit"
    cat = bst.cat_route(road, top, crs)
    if not cat or not cat["feasible"]:
        return None, "cat"
    lift = bst.lift_line(b.core.to_metres(geom, crs), z, dst, crs, road)
    if not lift or not geom.covers(lift[1]):
        return None, "lift"
    return dict(metrics=metrics, evidence=ev, low=review["low"], top=top, distance=distance,
                cat=cat, lift=lift), "discretion"


def needs(natural, fits, miss, registry):
    if miss and (not natural or not fits or registry):
        raise ValueError("discretion requires a natural return, lift fit and clear registry")
    keys = ["mesh_src=G02-22"]
    if not natural:
        keys.append("return_graded")
    if not fits:
        keys.append("tbar_flag")
    if miss:
        keys.append("discretion")
    if registry:
        keys.append("verify-doyu")
    return keys


def card(name, base, geom, result, town, mode, miss, road, station):
    m, ev = result["metrics"], result["evidence"]
    registry = town["registry"]
    natural = mode == "natural"
    crs = b.core.local_crs(geom)
    local = b.core.to_metres(geom, crs)
    key = c.digest(geom)
    refs = [dict(所在=p["所在"], 地番=p["地番"]) for _, p, _ in base]
    # A discretion return is not a natural pass. Audit the actual geometry
    # independently of the Run 90 helper's hard-coded return threshold.
    if not miss:
        site = preview.audit_site(name, base, geom, result, town["region"], source=old.SOURCE, registry=registry)
        if not site:
            return
    if not natural and not all(k in ev and geom.covers(sh.geometry.shape(ev[k]["geometry"]))
                               for k in ("return_track", "graded_5m_track")):
        return
    location, _ = b.japan.screen_towns({key: (geom, False)})[key]
    if not location or location[1] != name or (location in b.japan.LISTED) != registry:
        return
    plans = [p for p, _ in b.permits.features(b.japan.CACHE / "A13-15_01_GML.zip", geom.envelope.buffer(.001))]
    permit = b.permits.permit_level(0, local.intersection(b.core.to_metres(sh.union_all(plans), crs)).area/10000)
    sha, = {r[2] for r in base}
    parcels = [dict(ref, geometry=sh.geometry.mapping(g), area_m2=round(b.core.to_metres(g, crs).area, 2))
               for ref, (g, _, _) in zip(refs, base)]
    row = dict(municipality=name, parcels=refs, parcel_count=len(base), area_ha=local.area/10000,
               parcel_geometries=[p["geometry"] for p in parcels], chiban_source="MOJ 2026 XML "+sha)
    audit = preview.audit.audit(key, row, dict(geometry=sh.geometry.mapping(geom)),
                                {preview.audit.key(p): g for g, p, _ in base}, {}, preview=True)
    if permit not in ("standard", "light") or audit["status"] not in inputs.PASSING or audit["fixes"]:
        return
    low = result["low"]
    cell = b.climate.mesh_code(*low[::-1])
    snow = {}
    for src in ("G02-12", "G02-22"):
        snow[src] = dict(cm=grid.depths({cell}, True, source=src).get(cell),
                         verdict=b.floor(name, low, region=town["region"], version="v1", source=src))
    lift = result["lift"]
    floor = snow[old.SOURCE]["verdict"]
    tier = classification(m, floor, natural, bool(lift), miss, registry)
    if not tier or floor == "fail":
        return
    attempt = (dict(reason="fits", line=list(lift[1].coords)) if lift else
               bst.lift_line(local, ev["grid"], ev["dst"], crs, road, fixed_base=station, diagnose=True))
    vertical = m["return_msr"]["median"] if natural else m["graded_1a"]
    keys = needs(natural, bool(lift), miss, registry)
    return dict(town=name, fingerprint=key, audit=audit, permit=permit, snow=snow, low=low, cell=cell,
                snow_robust=snow["G02-12"]["verdict"] == "pass", needs=keys,
                lane="verify-doyu" if registry else "base", natural=natural, miss=miss,
                tier=tier,
                relief=m["relief_1a"], median=m["return_msr"]["median"], p25=m["return_msr"]["p25"],
                graded=[m["graded_3m"], m["graded_5m"]], steep=m["steep_msr"]["median"],
                road_m=result["distance"], **efficiency(result["cat"], vertical), station=station,
                flag=not lift, reason=attempt["reason"], dem=m["dem1a_sha256"],
                map=dict(base=sh.geometry.mapping(geom), parcels=parcels, cat=result["cat"]["path"],
                         natural=return_outline(ev, crs, geom) if natural else None,
                         track=None if natural else ev["return_track"]["geometry"], tbar=attempt.get("line")))


class Resume(old.Search):
    def __init__(self, towns, group):
        super().__init__(towns)
        self.used.update(exclusions())
        slots, tiles = CAPS[group]
        self.budget = c.Budget(tiles=tiles, components=slots)

    def test_base(self, name, base, indices, pistes):
        geom = sh.union_all([r[0] for r in base])
        key = c.digest(geom)
        row = dict(outline=key, gate="limit")
        if key in self.tested:
            return dict(row, gate="repeat")
        if not self.budget.reserve(c.tiles(geom)):
            return row
        self.tested.add(key)
        town = self.towns[name]
        stats, review = Counter(), {}
        detail = dict(region=town["region"], lane="component")
        result = bst.evaluate(name, base, [], indices, pistes, stats, trim=detail, policy=self.policy,
                              component=dict(graded=True), review=review,
                              reserve=lambda g: self.budget.reserve(c.tiles(g), 0))
        row.update(gate=c.reason(stats), **{k:v for k,v in detail.items() if k not in ("lane","region")})
        m = review.get("metrics")
        if not m:
            return row
        mode = "natural" if c.natural(m) else "graded"
        miss = None
        if row["gate"] == "road" and c.natural(m):
            result = self.restation(name, row, base, geom, indices, town["region"], m)
        if row["gate"] == "floor" and row.get("floor") != "fail" and exception(m):
            row.update(gate="unverified", miss=exception(m)[1])
        if row["gate"] in ("relief", "return") and exception(m):
            mode, miss = exception(m)
            result, row["gate"] = construction(name, base, geom, indices, review, self.budget, mode)
            row["miss"] = miss
        low = result["low"] if result else review.get("low")
        if low:
            row["base_cell"] = b.climate.mesh_code(*low[::-1])
        if result:
            row.update(cat=True, tbar=bool(result["lift"]))
            lots = bst.parcel_keys(name, [p for _, p, _ in base])
            if self.used & lots:
                row["gate"] = "shared_lot"
            else:
                station = row.get("station") == "passed"
                access = low if station else b.access(low, indices[4])[1]
                site = card(name, base, geom, result, town, mode, miss, access, station)
                if site and site["tier"] == "unverified":
                    row.update(gate="unverified", floor=site["snow"][old.SOURCE]["verdict"])
                elif site:
                    site["km"] = old.distances(geom, self.lifts, self.areas)
                    self.used.update(lots)
                    self.sites.append(site)
                else:
                    row["gate"] = "audit"
        return row


def component(row, base, budget, roads):
    geom = sh.union_all([r[0] for r in base])
    m, info = c.measure(geom, budget, graded=True)
    row["gate"] = "limit"
    if m is None:
        return
    row.update(coverage_ratio=m["coverage_ratio"], relief_1a=m["relief_1a"], dem1a_sha256=m["dem1a_sha256"],
               graded_3m=m["graded_3m"], graded_5m=m["graded_5m"])
    if not m["return_msr"]:
        row["gate"] = "coverage"
        return
    row.update(median=m["return_msr"]["median"], p25=m["return_msr"]["p25"], steep=m["steep_msr"]["median"])
    if not c.natural(m) and (m["graded_1a"] or 0) < inputs.RETURN_MIN and not exception(m):
        row["gate"] = "return"
        return
    row.update(gate="corridor", trims=[])
    return c.trims([r[0] for r in base], roads, c.corridor(geom, info), b.core.local_crs(geom))


def measure(group):
    towns = scope(group)
    search = Resume(towns, group)
    budget = search.budget
    work = []
    for name, rows, _, studies, paths, indices, _, pistes in old.inventory(towns):
        work.extend(resolve(name, towns[name], rows, studies, paths, indices, budget))
    depths = grid.depths({r["priority_cell"] for r, _ in work if r["priority_cell"]}, True, source=old.SOURCE)
    for row, _ in work:
        row["priority_cm"] = depths.get(row["priority_cell"])
    work.sort(key=lambda pair: priority(pair[0]))
    queue = deque()
    # Each deferred outline gets its turn before any one corridor can exhaust
    # the remaining budget on combinatorial expansions.
    for row, base in work:
        if row["stage"] == "component":
            chain = component(row, base, budget, indices[-1])
            if chain:
                queue.append((row, base, chain))
        else:
            row.update(search.test_base(row["town"], base, indices, pistes))
        print(group, row["town"], row["index"], row["gate"], budget.used, len(budget.keys), flush=True)
    while queue:
        row, base, chain = queue.popleft()
        ids = next(chain, None)
        if ids is None:
            continue
        trial = search.test_base(row["town"], [base[i] for i in ids], indices, pistes)
        row["trims"].append(trial)
        print(group, row["town"], row["index"], "trim", trial["gate"], budget.used, len(budget.keys), flush=True)
        if trial["gate"] not in ("passed", "discretion", "shared_lot", "limit"):
            queue.append((row,base,chain))
    return dict(rows=[r for r,_ in work], slots=budget.used, tiles=len(budget.keys)), search.sites


def rank_key(site):
    return (len(site["needs"]), not site["snow_robust"], not site["view_targets"],
            site["cat_km_per_100m"], site["road_m"], site["steep"], site["fingerprint"])


def rank(sites):
    if not sites:
        return
    from snowrecon_resorts import batch_views
    views = batch_views({r["fingerprint"]: sh.geometry.shape(r["map"]["base"]) for r in sites}, endpoints=True)
    for site in sites:
        view = views[site["fingerprint"]]
        site.update(view)
        site["map"]["rays"] = {k:[view["observer"], p] for k,p in view["targets"].items()
                               if p and view["observer"] and view["view_clear_m"][k] is not None}
        site["id"] = "R93-"+site["fingerprint"][:12]
    sites.sort(key=rank_key)


def funnel(rows):
    return dict(records=len(rows), measured=sum("coverage_ratio" in r for r in rows),
                full=sum(r.get("coverage_ratio")==1 for r in rows),
                gates=dict(Counter(r["gate"] for r in rows)),
                discretion=sum(r["gate"]=="discretion" for r in rows),
                finds=sum(r["gate"]=="passed" for r in rows),
                limit=sum(r["gate"]=="limit" for r in rows))


def totals(rows, names):
    summary = {}
    for name in names:
        trials = [r for r in rows if r["town"]==name]
        stages = {s:funnel([r for r in trials if r["stage"]==s]) for s in sorted({r["stage"] for r in trials})}
        trims = [t for r in trials for t in r.get("trims", [])]
        summary[name] = dict(inputs=funnel(trials), stages=stages, expansions=funnel(trims))
    return summary


def packet(sites):
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow("id town 所在 地番 area_m2 lane tier needs G02-12_cm G02-22_cm audit map".split())
    for s in sites:
        link = "https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_g02_22_resume.html#"+s["id"]
        for p in s["map"]["parcels"]:
            out.writerow([s["id"], s["town"], p["所在"], p["地番"], p["area_m2"], s["lane"], s["tier"],
                          " ".join(s["needs"]), s["snow"]["G02-12"]["cm"], s["snow"]["G02-22"]["cm"],
                          s["audit"]["status"], link])
    return buf.getvalue()


def context(sites):
    """Reuse the HB outline builder without writing into the shared neighbor inventory."""
    if not sites:
        return
    geoms = [sh.geometry.shape(s["map"]["base"]) for s in sites]
    window = sh.union_all([g.buffer(.002) for g in geoms])
    sources = c.trim.sources(window)
    lots = [g for pin, _ in sources for g, _, _ in c.trim.archive((pin, window))]
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "outlines.geojson"
        for site, geom in zip(sites, geoms):
            props = dict(parcel_geometries=[p["geometry"] for p in site["map"]["parcels"]])
            b.write_neighbors(path, props, geom, surrounding=lots)
            site["map"]["outlines"] = json.loads(path.read_bytes())["features"][0]["geometry"]


def publish(report):
    context(report["sites"])
    PACKET.write_text(packet(report["sites"]))
    report["_inputs"][inputs.RESUME_PACKET] = hashlib.sha256(PACKET.read_bytes()).hexdigest()
    REPORT.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", default=",".join(GROUPS))
    names = parser.parse_args().groups.split(",")
    if names != [k for k in GROUPS if k in names]:
        parser.error("use ordered groups")
    stamps = inputs.stamp(SOURCES, product=inputs.RESUME)
    groups, sites = {}, []
    with ProcessPoolExecutor(len(names)) as pool:
        jobs = {k:pool.submit(measure, k) for k in names}
        for group, job in jobs.items():
            result, found = job.result()
            result["towns"] = totals(result["rows"], GROUPS[group])
            print(group, result["slots"], result["tiles"], len(found), flush=True)
            for name, town in result["towns"].items():
                print(name, town["inputs"], town["expansions"], flush=True)
            groups[group] = result
            sites.extend(found)
    rank(sites)
    if stamps != inputs.stamp(SOURCES, product=inputs.RESUME):
        raise ValueError("inputs changed")
    if names == list(GROUPS):
        report = dict(_inputs=stamps, discretion_sha256=DISC_SHA, groups=groups, sites=sites)
        publish(report)


if __name__ == "__main__":
    main()
