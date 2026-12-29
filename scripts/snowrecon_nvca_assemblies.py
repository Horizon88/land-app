"""Nevada-only assembly search. Run from the repo root with #218 and #210 inputs."""
import json
import re
import shutil
from collections import Counter, defaultdict, deque
from unittest.mock import patch

import shapely as sh
from shapely.geometry import shape
import snowrecon_nevada as nevada
import snowrecon_nv_sweep as nv
import snowrecon_truckee as t
from snowrecon_truckee import west, us, carson
from snowrecon_inputs import stamped

OUT = nv.OUT.parent / "nvca-assemblies"
WORK = nv.mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/nvca-assemblies/index.json"
SOURCES = {"nevada": "../nevada/index", "nv-sweep": "nv-sweep/index",
           "carson": "carson/index", "truckee": "truckee/plots", "snake-schell": "snake-schell/plots"}
CRS = 32611
MAX_MEMBERS = 5
MIN_EDGE = 20


def guard():
    WORK.mkdir(exist_ok=True, parents=True)
    free = shutil.disk_usage(WORK).free
    print("Free bytes", free, flush=True)
    if free < 5 * nv.GIB:
        raise SystemExit("At least 5 GiB free required")
    return free


def floor(method, lat, lon):
    if method == "Sierra":
        fit = carson.floor_for((lat, lon), *t.stations())
        return dict(n=fit["floor_stations"], floor_m=fit["floor_m"], se_m=fit["se_m"])
    fit = us.floor(lat, lon)
    return {k: fit[k] for k in ("n", "r2", "floor_m", "se_m")}


def ids(row):
    return tuple(sorted(p.strip() for p in row["parcel"].split("+")))


def inventory():
    rows, audit, snapshots = {}, [], {}
    for deck, file in SOURCES.items():
        path = OUT.parent / (file + ".json")
        snapshots[deck] = us.file_digest(path)
        for r in json.loads(path.read_bytes())["rows"]:
            if deck == "snake-schell" or not r["area"].endswith(", NV"):
                continue
            method = "Sierra" if deck in ("truckee", "carson") else "R0"
            gate = r["binding_gate"]
            eligible = r["tier"] in ("near", "discretion") or (
                r["tier"] == "fail" and gate in ("intermediate", "vertical", "capacity"))
            fit = floor(method, r["lat"], r["lon"]) if eligible else None
            reason = "excluded"
            if eligible and fit["floor_m"] is not None:
                reason = "seed"
            elif eligible and (r["area"].startswith("Ruby ") or r["floor_m"] is not None):
                reason = "diagnostic"
            elif eligible:
                reason = "unverified"
            audit.append(dict(source=deck, id=r["snowrecon_id"], parcels=ids(r), tier=r["tier"],
                              binding_gate=gate, method=method, fit=fit, status=reason))
            if reason in ("seed", "diagnostic"):
                rows[r["snowrecon_id"]] = r
    return rows, dict(rows=audit, source_sha256=snapshots)


def parcels(bounds):
    params = dict(geometryType="esriGeometryEnvelope", geometry=",".join(map(str, bounds)),
                  inSR=4326, outSR=4326, where="1=1")
    n = nv.mt.query(nevada.SOURCE, dict(params, returnCountOnly="true", f="json"))["count"]
    keys = nv.mt.query(nevada.SOURCE, dict(params, returnIdsOnly="true", f="json"))["objectIds"] or []
    if len(set(keys)) != n:
        raise ValueError("Parcel count mismatch")
    features = []
    for off in range(0, n, 300):
        batch = keys[off:off+300]
        page = nv.mt.query(nevada.SOURCE, dict(objectIds=",".join(map(str, batch)), outSR=4326,
                          outFields=nv.FIELDS, f="geojson", geometryPrecision=8))
        if len(page["features"]) != len(batch):
            raise ValueError("Truncated parcel batch")
        for f in page["features"]:
            a = f["properties"]
            if set(a) != set(nv.FIELDS.split(",")):
                raise ValueError("Unexpected parcel attributes")
            features.append((a["County"], a["APN"], f["geometry"]))
    return features


def acquire(rows):
    for key, r in rows.items():
        path = WORK / (key + ".json")
        if path.exists():
            continue
        g = west.to_metres(shape(r["geometry"]), CRS)
        bounds = west.from_metres(g.buffer(4000).envelope, CRS).bounds
        data = parcels(bounds)
        print(key, len(data), flush=True)
        if nv.budget() + len(json.dumps(data)) >= 2 * nv.GIB:
            raise SystemExit("Scratch limit")
        nv.mt.save(path, dict(bounds=bounds, features=data))
        nv.budget()


def classify(p, ctx):
    land, fees, tribes, _ = ctx
    if len(tribes.query(p, predicate="intersects")):
        return "tribal"
    if any(p.intersection(land[i][1]).area > 0 for i in fees.query(p)):
        return "public"
    return "private"


def private_lots(data, county):
    raw = data["features"]
    counts = Counter(pid for name, pid, _ in raw if name == county)
    lots = {}
    for name, pid, geom in raw:
        if name != county or not re.fullmatch("[0-9-]{4,20}", pid or "") or counts[pid] != 1 or not geom:
            continue
        p = west.to_metres(sh.make_valid(shape(geom)), CRS)
        if p.geom_type == "Polygon" and p.is_valid and not p.is_empty:
            lots[pid] = p
    region = west.from_metres(sh.envelope(sh.union_all(list(lots.values()))), CRS)
    ctx = t.context("NV", region, CRS)
    classes = {pid: classify(p, ctx) for pid, p in lots.items()}
    return {i:p for i,p in lots.items() if classes[i] == "private"}, classes, ctx


def grow(lots, roots):
    """Enumerate connected supersets, recording the actual shared edge on each addition."""
    if not set(roots) <= lots.keys():
        return
    edges = defaultdict(dict)
    keys = sorted(lots)
    tree = sh.STRtree([lots[k] for k in keys])
    for i, a in enumerate(keys):
        for j in tree.query(lots[a], predicate="touches"):
            if i >= j:
                continue
            b = keys[j]
            length = lots[a].boundary.intersection(lots[b].boundary).length
            if length >= MIN_EDGE:
                edges[a][b] = edges[b][a] = length
    queue = deque([((roots[0],), [])])
    seen = set()
    while queue:
        members, evidence = queue.popleft()
        if members in seen:
            continue
        seen.add(members)
        pending = set(roots) - set(members)
        if not pending and len(members) > len(roots):
            yield members, evidence
        if len(members) >= MAX_MEMBERS:
            continue
        for a in members:
            for b, length in sorted(edges[a].items()):
                if b in members or (pending and b not in pending):
                    continue
                if any(lots[b].intersection(lots[k]).area > 0 for k in members):
                    continue
                queue.append((tuple(sorted((*members, b))), evidence + [dict(a=a, b=b, shared_m=length)]))


def prepare(key, row):
    county = row["area"].split(" · ")[-1].split(",")[0]
    path = WORK / (key + ".json")
    while True:
        data = json.loads(path.read_bytes())
        lots, classes, ctx = private_lots(data, county)
        groups = list(grow(lots, ids(row)))
        # Every member that can still grow must be strictly inside the query.
        interior = {pid for group, _ in groups if len(group) < MAX_MEMBERS for pid in group}
        bounds = sh.box(*data["bounds"])
        missing = [west.from_metres(lots[pid], CRS) for pid in interior
                   if not bounds.contains_properly(west.from_metres(lots[pid], CRS))]
        if not missing:
            break
        extent = sh.union_all([bounds, *missing]).envelope.buffer(0.001).bounds
        expanded = dict(bounds=extent, features=parcels(extent))
        if nv.budget() + len(json.dumps(expanded)) >= 2 * nv.GIB:
            raise SystemExit("Scratch limit")
        nv.mt.save(path, expanded)
    evidence = dict(members={i: classes.get(i, "ambiguous") for i in ids(row)},
                    bounds=data["bounds"], records=len(data["features"]), counts=Counter(classes.values()),
                    source_sha256=us.file_digest(path), combinations=len(groups))
    return county, lots, groups, ctx, evidence


def measure(ds, members, county, lots, ctx, method):
    p = sh.union_all([lots[i] for i in members])
    if p.geom_type != "Polygon" or not p.is_valid:
        raise ValueError("Non-contiguous assembly")
    c = west.from_metres(p.centroid, CRS)
    fit = floor(method, c.y, c.x)
    m = t.measure(ds, p, ctx, fit=fit)
    m["calibration"].update(r2=fit.get("r2"), basis="D_star" if fit["floor_m"] is not None else "unverified")
    row = dict(deck="west-us", area=county+", NV", parcel="+".join(members),
               snowrecon_id="NVA-"+county.upper().replace(" ", "")+"-"+"--".join(members),
               **m, **t.climate(m))
    # west.rank calls us.apply, which runs the shared unrounded evaluate().
    west.rank(row)
    row.update(tier=row["calibration"]["tier"], binding_gate=row["calibration"]["binding_gate"])
    return row


def route(key, row, meta):
    county, lots, groups, ctx, evidence = prepare(key, row)
    print(key, evidence["members"], len(groups), flush=True)
    _, ruby = nv.existing()
    old = defaultdict(list)
    for deck, file in SOURCES.items():
        for v in json.loads((OUT.parent / (file + ".json")).read_bytes())["rows"]:
            if v["area"].endswith(county + ", NV"):
                old[ids(v)].append((v["snowrecon_id"], v["passed"]))
    previous = {}
    pending = []
    for members, edges in groups:
        refs = {name for pids, entries in old.items() for name, passed in entries
                if pids == members or (passed and set(pids) <= set(members))}
        for pid in members:
            g = west.from_metres(lots[pid], CRS)
            refs.update(k for k, poly in ruby.items() if g.intersection(poly).area > 0.01 * min(g.area, poly.area))
        if refs:
            previous["+".join(members)] = sorted(refs)
        else:
            pending.append((members, edges))
    measured = []
    if pending:
        footprint = sh.envelope(sh.union_all([lots[i] for i in {j for m, _ in pending for j in m}]))
        provenance = evidence["dem"] = {}
        # All the parcels use UTM 11N. Use #218's native-tile reader with this
        # local projection for both the terrain raster and the parcel boundaries.
        with patch.object(nv.mt, "CRS", CRS), nv.local_terrain(west.from_metres(footprint, CRS), False, provenance) as ds:
            for members, edges in pending:
                v = measure(ds, members, county, lots, ctx, meta["method"])
                measured.append(dict(row=v, edges=edges))
                if len(measured) % 20 == 0:
                    print(key, len(measured), flush=True)
    return dict(evidence=evidence, previous=previous, measured=measured)


def run():
    free = guard()
    rows, audit = inventory()
    nv.mt.save(OUT / "seeds.json", audit)
    with patch.multiple(nv, WORK=WORK, PEAK_BYTES=0):
        acquire(rows)
        for meta in audit["rows"]:
            key = meta["id"]
            if key not in rows:
                continue
            result = route(key, rows[key], meta)
            result.update(free_before=free, peak_scratch_bytes=nv.PEAK_BYTES)
            if nv.budget() + len(json.dumps(result)) >= 2 * nv.GIB:
                raise SystemExit("Scratch limit")
            nv.mt.save(WORK / (key + ".result"), result)
            nv.budget()


def outlines(row, key):
    data = json.loads((WORK / (key + ".json")).read_bytes())
    county = row["area"].split(",")[0]
    lots = {pid: sh.make_valid(shape(g)) for name, pid, g in data["features"]
            if g and name == county and pid in ids(row)}
    outline = sh.union_all(list(lots.values()))
    row["geometry"] = outline.__geo_interface__
    lines = []
    for name, pid, geom in data["features"]:
        if not geom or name != county:
            continue
        g = sh.make_valid(shape(geom))
        if g.geom_type in ("Polygon", "MultiPolygon") and g.distance(outline) < 0.005:
            lines.extend(sh.get_parts(g.boundary))
    row["neighbors"] = sh.MultiLineString(lines).__geo_interface__


def publish():
    seeds = json.loads((OUT / "seeds.json").read_bytes())
    results, candidates, prior, seen = {}, [], {}, set()
    assemblies = []
    tiers, bindings = Counter(), Counter()
    peak, free = 0, None
    for meta in seeds["rows"]:
        if meta["status"] not in ("seed", "diagnostic"):
            continue
        key = meta["id"]
        data = json.loads((WORK / (key + ".result")).read_bytes())
        free = free or data["free_before"]
        peak = max(peak, data["peak_scratch_bytes"])
        results[key] = data["evidence"]
        prior.update(data["previous"])
        examples = {}
        for item in data["measured"]:
            row = item["row"]
            parcel = row["parcel"]
            if parcel in seen:
                continue
            seen.add(parcel)
            diagnostic = meta["status"] == "diagnostic"
            cal = row["calibration"]
            assemblies.append(dict(seed=key, diagnostic=diagnostic, parcels=ids(row), m2=row["m2"],
                                   edges=item["edges"], lat=row["lat"], lon=row["lon"],
                                   drop=row["drop"], floor_m=cal["floor_m"], n=cal["n"],
                                   tier=row["tier"], binding_gate=row["binding_gate"], gates=cal["gates"]))
            if diagnostic:
                continue
            tiers[row["tier"]] += 1
            binding = row["binding_gate"]
            if binding:
                bindings[binding] += 1
            if row["tier"] in ("fail", "unverified"):
                if binding not in examples or row["score"] > examples[binding]["score"]:
                    examples[binding] = row
            else:
                candidates.append((key, row))
        candidates.extend((key, r) for r in examples.values())
    cards = []
    for key, row in candidates:
        outlines(row, key)
        cards.append(row)
    cards.sort(key=lambda r: (nv.swan.TIERS.index(r["tier"]), -r["score"], r["parcel"]))
    sites = nv.swan.pass_sites(cards)
    summary = dict(unknown_floors=sum(not a["diagnostic"] and a["floor_m"] is None for a in assemblies),
                   screened=sum(tiers.values()), passes=tiers["pass"], distinct_pass_sites=len(sites),
                   tiers={k:tiers[k] for k in nv.swan.TIERS}, binding_gates=bindings,
                   diagnostic=sum(a["diagnostic"] for a in assemblies))
    _, ruby = nv.existing()
    protected = sorted([s["id"] for s in seeds["rows"] if s["tier"] == "pass"] + list(ruby))
    report = dict(**summary, seeds=results, assemblies=assemblies, sites=sites, prior=len(prior),
                  protected_ids=protected,
                  also_in=prior, new_ids=[r["snowrecon_id"] for r in cards], free_before=free,
                  free_after=shutil.disk_usage(WORK).free, peak_scratch_bytes=peak)
    nv.mt.save(OUT / "report.json", report)
    nv.mt.save(OUT / "index.json", stamped(PRODUCT, dict(**summary, rows=cards)))
    print(summary, len(cards), flush=True)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["build"]:
        run()
    elif sys.argv[1:] != ["publish"]:
        raise SystemExit("Use build or publish")
    publish()
    # Only remove this run's own allow-listed parcel and terrain intermediates.
    for meta in json.loads((OUT / "seeds.json").read_bytes())["rows"]:
        if meta["status"] in ("seed", "diagnostic"):
            for suffix in (".result", ".json"):
                (WORK / (meta["id"] + suffix)).unlink(missing_ok=True)
