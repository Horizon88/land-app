"""Idaho and Wyoming R0 expansion, keeping the first assembly wave immutable."""

from types import SimpleNamespace
from contextlib import contextmanager
import rasterio
import numpy as np
from collections import Counter, defaultdict
from functools import lru_cache
import re, shutil, sys
import shapely as sh
from shapely.ops import transform
import snowrecon_mtidwy_assemblies as first
import snowrecon_mtid_gaps as gaps
from snowrecon_mtidwy_assemblies import recovery as rec, c, mt, us, ids, swan, read, digest, members

OUT = first.OUT.parent / "idwy-assemblies-2"
WORK = mt.CACHE / OUT.name
PRODUCT = "docs/snowrecon_us/idwy-assemblies-2/index.json"
GIB = 2**30
FOCUS = {
    "ID": set("Bonner Boundary Benewah Latah Idaho Fremont Teton Adams Washington".split()),
    "WY": set("Teton Sublette Lincoln Park".split()),
}


def disk():
    free = shutil.disk_usage(mt.CACHE).free
    scratch = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    if free < 5 * GIB or scratch > 2 * GIB:
        raise RuntimeError("Disk guard")
    return free, scratch


def private_groups(key):
    state = "WY" if key == "wy" else "ID"
    regions = rec.counties(state.lower())
    prior = gaps.prior() if key == "gaps" else set(rec.source(key, "report")["also_in"])
    bycell = defaultdict(list)
    if key == "id":
        # #221's staged features already resolve duplicates and ambiguous county IDs.
        eligible = {str(r["cell"]) for r in ids.rows() if ids.eligible(r)}
        for path in sorted(ids.WORK.glob("stage-*/dnrc-*.json")):
            cell = path.stem.split("-")[-1]
            if cell not in eligible:
                continue
            for f in first.checked(read(path)["features"], "PARCELID,PropType"):
                if f["properties"]["PropType"] == "private":
                    bycell[cell].append((f["properties"]["PARCELID"], f))
    elif key == "gaps":
        seen = set()
        for cell, county, path in rec.pages(key):
            fields = gaps.GAPS[county][1]
            features = [(county, fields, f) for f in first.checked(read(path)["features"], fields)]
            lots, names, _ = ids.configured(gaps.inventory, context=rec.context)(
                "ID", features, seen, prior, Counter()
            )
            yield cell, lots, names
        return
    else:
        entries = defaultdict(dict)
        for cell, _, path in rec.pages(key):
            data = rec.batch(path, key, None)
            if not data["features"]:
                continue
            mask = rec.mask_tree(key, cell)
            field = rec.FIELDS[key].split(",")[0]
            for f in data["features"]:
                pid = f["properties"][field]
                if not re.fullmatch("[0-9]{14}" if state == "WY" else "[A-Z0-9.-]{5,24}", pid or ""):
                    continue
                if f["geometry"] and len(
                    mask.query(sh.geometry.shape(f["geometry"]), predicate="intersects")
                ):
                    entries[pid].setdefault(digest(f), (cell, f))
        for pid, variants in sorted(entries.items()):
            if len(variants) == 1:
                ((cell, f),) = variants.values()
                bycell[cell].append((pid, f))
    for cell, features in sorted(bycell.items()):
        lots, names = {}, {}
        for pid, f in features:
            if pid in prior:
                continue
            g = sh.geometry.shape(f["geometry"])
            if not g.is_valid or g.geom_type != "Polygon" or g.is_empty:
                continue
            p = swan.project(g)
            pt = transform(mt.inverse, p.centroid)
            county = next((name for name, (_, b) in regions.items() if b.covers(pt)), None)
            attrs = f["properties"]
            if not county or county == "Custer" or (key == "south" and county not in rec.SOUTH):
                continue
            if (
                attrs.get("County", county) != county
                or (attrs.get("jurisdicti", county) or "").upper() != county.upper()
            ):
                continue
            if rec.exclusion(p, attrs, state):
                continue
            lots[pid] = p
            names[pid] = county
        yield cell, lots, names


def prep():
    WORK.mkdir(parents=True, exist_ok=True)
    free, _ = disk()
    mt.save(WORK / "before.json", dict(free=free))
    for key in ("id", "gaps", "south", "wy"):
        for cell, lots, names in private_groups(key):
            disk()
            if not lots:
                continue
            area = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
            tiles = list(mt.tiles(area.bounds))
            print(key, cell, len(lots), Counter(names.values()), tiles, flush=True)
            mt.save(
                WORK / f"lots-{key}-{cell}.json",
                dict(
                    key=key,
                    cell=cell,
                    tiles=tiles,
                    names=names,
                    polys={k: p.wkb_hex for k, p in lots.items()},
                ),
            )


def replay(path):
    disk()
    d = read(path)
    output = WORK / path.name.replace("lots-", "replay-")
    if output.exists():
        return
    key = d["key"]
    state = "WY" if key == "wy" else "ID"
    lots = {k: sh.from_wkb(bytes.fromhex(p)) for k, p in d["polys"].items()}
    area = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
    codes = [code for code, g in rec.counties(state.lower()).values() if g.intersects(area.buffer(0.025))]
    roads = c.roads(area, codes)

    # Preserve each source grid's origin. #217 used a non-aligned merge.
    def merge(files, bounds):
        paths = [rec.tile(p.stem.split("_")[-1]) for p in files]
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_TIMEOUT="45",
            GDAL_HTTP_MAX_RETRY="2",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        ):
            z, grid = first.sweep.merge(
                paths, bounds=bounds, masked=True, target_aligned_pixels=key in ("id", "gaps")
            )
            if np.ma.getmaskarray(z).any():
                affected = first.sweep.raster(
                    [transform(mt.inverse, p.buffer(50)) for p in lots.values()], z.shape[1:], grid
                )
                if (np.ma.getmaskarray(z)[0] & affected).any():
                    raise ValueError("Missing terrain on parcel")
            return z.filled(-999999), grid

    dem = SimpleNamespace(**dict(vars(mt), fetch=lambda _: None))
    terrain = contextmanager(ids.configured(first.sweep.terrain.__wrapped__, mt=dem, merge=merge))
    stats = c.counts()
    rows = []
    singles = set()

    def measure(ds, p, group, name, county, road, public, forest, drop):
        row = first.belt.measure(ds, p, group, name, county, road, public, forest, drop)
        if len(group) == 1:
            singles.add(group[0])
        rows.append(dict(group=group, county=county, gate=row["binding_gate"], tier=row["tier"], drop=drop))
        return row

    # Proximity does not affect the route gates. Test contact separately against the full PAD trees.
    empty = sh.STRtree([])
    route = ids.configured(c.route, belt=SimpleNamespace(measure=measure))
    print("start", path.stem, d["tiles"], flush=True)
    with terrain(area) as (ds, _):
        route(ds, lots, d["names"], list(lots.items()), roads, empty, empty, path.stem, stats, state)
        for pid, p in lots.items():
            if pid in singles:
                continue
            road = p.distance(roads.geometries[roads.nearest(p)])
            if road > us.CFG["road_limit_m"]:
                gate = "road"
            else:
                w = c.geometry_window(ds, [p])
                z = ds.read(1, window=w)
                vals = z[c.geometry_mask([p], z.shape, ds.window_transform(w), invert=True)]
                if not vals.size or not np.isfinite(vals).all():
                    continue
                if float(vals.max()) - float(vals.min()) >= us.screening_relief_m():
                    raise ValueError(pid)
                gate = "relief"
            rows.append(dict(group=[pid], county=d["names"][pid], gate=gate, tier="rejected"))
    mt.save(output, dict(stats=stats, rows=rows))
    print("done", path.stem, stats["routed"], flush=True)


def replay_all(cached_only=False):
    paths = sorted(
        WORK.glob("lots-*.json"),
        key=lambda p: (
            any(rec.tile(t).startswith("/") and "vsicurl" in rec.tile(t) for t in read(p)["tiles"]),
            p.name,
        ),
    )
    for path in paths:
        if cached_only and any(rec.tile(t).startswith("/vsicurl/") for t in read(path)["tiles"]):
            continue
        replay(path)


def pool_c():
    for key in ("wyoming", "wy-ranch", "wave2", "panhandle", "west-us"):
        if key == "wyoming":
            rows = read(OUT.parent / key / "screen.json")["rows"]
        elif key == "west-us":
            rows = read(first.ROOT / "docs/snowrecon_inholdings.json")["rows"]
        elif key == "wy-ranch":
            rows = read(OUT.parent / key / "index.json")["rows"]
        else:
            rows = first.deck(key)
        for r in rows:
            if r["area"][-2:] in ("ID", "WY"):
                yield key, r


@lru_cache(None)
def blocked():
    excluded = defaultdict(set)
    for _, r in first.targets():
        if r["area"][-2:] in ("ID", "WY"):
            for k in members(r):
                excluded[k].add(first.identity(r))
    for r in read(first.OUT / "assemblies.json")["rows"]:
        if r["area"][-2:] in ("ID", "WY"):
            for k in r["parcels"]:
                excluded[k].add(first.identity(r))
    return dict(excluded)


def prior():
    seen, passes = first.prior()
    for r in read(first.OUT / "assemblies.json")["rows"]:
        seen[members(r)] = first.identity(r)
    for _, r in pool_c():
        if r.get("id"):
            seen[members(r)] = r["id"]
    return seen, passes


def edge(p, tree):
    # Intersect the parcel perimeter with the dissolved fee footprint, once.
    geoms = tree.geometries[tree.query(p.boundary, predicate="intersects")]
    return float(p.boundary.intersection(sh.union_all(geoms)).length) if len(geoms) else 0.0


def contact(p, state):
    return edge(p, rec.context(state)[1])


def available():
    sources = read(ids.OUT / "sources.json")
    sources.update(read(OUT.parent / "mtid-gaps/sources.json")["ID"])
    return {
        name: spec["status"]
        for name, spec in sources.items()
        if spec["status"] != "available" and name not in gaps.GAPS
    }


def seeds(cached_only=False):
    disk()
    seen, _ = prior()
    rows = []
    jobs = []
    taken = set()
    unavailable = available()

    def consider(pool, key, area, group, gate, tier, p=None, old=None):
        group = tuple(sorted(group))
        state = area[-2:]
        county = area[:-4]
        name = (
            (old.get("snowrecon_id") or old["id"])
            if old
            else "SWP-" + state + "-" + digest(group)[:16].upper()
        )
        refs = sorted({id for k in group for id in blocked().get(k, ())})
        reason = None
        if refs:
            reason = "wave1"
        elif state == "ID" and county in unavailable:
            reason = "unavailable"
        elif group in taken:
            reason = "duplicate"
        elif pool != "c" and group in seen:
            reason = "published"
        elif pool == "b" and county not in FOCUS[state]:
            reason = "outside focus"
        elif pool == "b" and not contact(p, state):
            reason = "no forest contact"
        elif pool != "b" and (tier == "unverified" or old and old["floor_m"] is None):
            reason = "unverified"
        elif pool == "a" and gate not in ("capacity", "intermediate", "vertical"):
            reason = gate or tier
        elif gate in ("floor", "steep"):
            reason = gate
        elif len(group) >= first.MAX_PARTS:
            reason = "cap"
        elif "," in county:
            reason = "multiple counties"
        elif old and not old.get("geometry"):
            reason = "missing outline"
        if not reason:
            if old:
                lat, lon = old["lat"], old["lon"]
                geom = old["geometry"]
            else:
                lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
                geom = first.outline(p)
            f = us.floor(lat, lon)
            if f["floor_m"] is None:
                reason = "missing fit"
            elif old and f["floor_m"] != old["floor_m"]:
                reason = "different R0"
        row = dict(
            id=name,
            pool=pool,
            deck=key,
            area=area,
            parcels=group,
            binding_gate=gate,
            tier=tier,
            excluded=reason,
            also_in=refs,
        )
        rows.append(row)
        if reason:
            return
        taken.add(group)
        station = next(
            s["id"]
            for s in sorted(
                f["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2])
            )
            if us.storm(s["id"])["snwd"]["interval"]
        )
        row["floor_m"] = f["floor_m"]
        jobs.append(
            (
                key,
                dict(
                    snowrecon_id=name,
                    area=area,
                    parcel=" + ".join(group),
                    lat=lat,
                    lon=lon,
                    zone=old.get("zone", area) if old else "cell-" + key.rsplit("-", 1)[-1],
                    geometry=geom,
                    station=us.storm(station)["ghcn_id"],
                    pilot_storm_days=us.storm(station)["snwd"]["interval"],
                    floor_m=f["floor_m"],
                ),
            )
        )

    decisions = []
    for key, r in pool_c():
        v = r.get("calibration", r)
        decisions.append((key, r.get("snowrecon_id", r.get("id")), v["tier"], r.get("passed")))
        consider("c", key, r["area"], members(r), v["binding_gate"], v["tier"], old=r)
    replayed = {}
    pending = []
    for path in sorted(WORK.glob("lots-*.json")):
        data = read(path)
        dest = WORK / path.name.replace("lots-", "replay-")
        if not dest.exists():
            pending.append(dict(cell=path.stem, tiles=data["tiles"], parcels=sorted(data["names"])))
            continue
        result = read(dest)
        replayed[path.stem] = dict(routed=result["stats"]["routed"], sha256=digest([data, result]))
        state = "WY" if data["key"] == "wy" else "ID"
        for r in result["rows"]:
            p = sh.union_all([sh.from_wkb(bytes.fromhex(data["polys"][k])) for k in r["group"]])
            consider(
                "b" if r["tier"] == "rejected" else "a",
                path.stem,
                r["county"] + ", " + state,
                r["group"],
                r["gate"],
                r["tier"],
                p,
            )
    if not cached_only:
        routed = Counter()
        for cell, evidence in replayed.items():
            routed[cell.split("-")[1]] += evidence["routed"]
        if pending or routed != {"id": 123, "south": 10, "wy": 41, "gaps": 5}:
            raise ValueError("Incomplete source replay")
    counts = {k: Counter(r["area"] for r in rows if r["pool"] == k and not r["excluded"]) for k in "abc"}
    mt.save(
        OUT / "seeds.json",
        dict(
            rows=rows,
            counts=counts,
            exclusions=Counter(r["excluded"] for r in rows if r["excluded"]),
            unavailable=unavailable,
            decisions=digest(decisions),
            regeneration=digest(replayed),
            replayed=replayed,
        ),
    )
    plan = []
    for key, r in jobs:
        tiles = list(mt.tiles(sh.geometry.shape(r["geometry"]).buffer(0.025).bounds))
        plan.append(
            dict(
                id=first.identity(r),
                tiles=tiles,
                missing=[k for k in tiles if rec.tile(k).startswith("/vsicurl/")],
            )
        )
    mt.save(
        OUT / "plan.json",
        dict(
            free_before=read(WORK / "before.json")["free"],
            cached_only=cached_only,
            rows=plan,
            pending=pending,
        ),
    )
    mt.save(WORK / "jobs.json", jobs)
    print(counts, len(jobs), len(pending), flush=True)


def targets():
    return read(WORK / "jobs.json")


def service(state, county):
    if state not in ("ID", "WY") or (state == "ID" and county in available()):
        raise ValueError("Out of scope")
    url, fields = first.service(state, county)
    if state == "WY" and not set(fields.split(",")) <= set(
        "parcelnb,accountno,jurisdicti,landgrossa,taxyear".split(",")
    ):
        raise ValueError("Fields")
    if state == "ID":
        expected = (
            read(OUT.parent / "mtid-gaps/sources.json")["ID"][county]
            if county in gaps.GAPS
            else read(ids.OUT / "sources.json")[county]
        )
        if fields != expected["outFields"]:
            raise ValueError("Fields")
    return url, fields


page = ids.configured(first.page, WORK=WORK)
result_path = ids.configured(first.result_path, WORK=WORK)
base_inventory = ids.configured(first.inventory, page=page, service=service)


def inventory(r):
    polys, attrs = base_inventory(r)
    for k in blocked():
        polys.pop(k, None)
    return polys, attrs


def fetch():
    acquire = ids.configured(first.acquire, WORK=WORK, OUT=OUT, disk=disk, page=page, service=service)
    with first.ThreadPoolExecutor(3) as pool:
        list(pool.map(acquire, targets()))


def configure(fn, **kw):
    return ids.configured(
        fn,
        WORK=WORK,
        OUT=OUT,
        PRODUCT=PRODUCT,
        targets=targets,
        inventory=inventory,
        disk=disk,
        prior=prior,
        result_path=result_path,
        edge=edge,
        **kw,
    )


def graph():
    # The shared builder iterates all three states. Never load MT land for this lane.
    def context(state):
        return (None, None, None) if state == "MT" else rec.context(state)

    context.cache_clear = rec.context.cache_clear
    configure(first.graph, recovery=SimpleNamespace(**dict(vars(rec), context=context)))()


def run():
    configure(first.run)()
    for _, r in targets():
        path = result_path(first.identity(r))
        if path.exists():
            result = read(path)
            for row in result["rows"]:
                row["snowrecon_id"] = row["snowrecon_id"].replace("ASM-", "IDW-")
            mt.save(path, result)


def outline(p):
    # Inverse projection can curve long edges. Densify in metres before projecting.
    g = transform(mt.inverse, p)
    if not g.is_valid:
        g = transform(mt.inverse, sh.segmentize(p, 20))
        if (
            not g.is_valid
            or g.geom_type != "Polygon"
            or swan.project(g).symmetric_difference(p).area > 0.01
        ):
            raise ValueError("Outline changed")
    return g.__geo_interface__


def publish():
    configure(first.publish, outline=outline)()


def check_fields(files):
    _, data, _, _, plan = files
    cells = set(data["replayed"]) | {row["cell"] for row in plan["pending"]}
    if any(not re.fullmatch(r"lots-(?:(?:id|south|wy)-|gaps-(?:Adams|Elmore))\d+", name) for name in cells):
        raise ValueError("Unknown cell")
    fields = set(
        "a b c cell exclusions pending pool regeneration rejected relief replayed restricted sha256 tenure unavailable wave1 wy-ranch wyoming".split()
    )
    fields.update(
        {
            "missing fit",
            "no forest contact",
            "no open layer located",
            "no public layer located",
            "outside focus",
            "Bear Lake, ID",
            "Big Horn, WY",
        }
    )
    fields.update(available())
    for areas in data["counts"].values():
        if any(not re.fullmatch(r"[A-Z][a-z]+, (ID|WY)", name) for name in areas):
            raise ValueError("County")
        fields.update(areas)
    ids.configured(first.check_fields, DECKS=set(first.DECKS) | cells | fields)(files)


def validate(metrics=None):
    # Wave one selects fallback automatically below 5 GiB. Here the guard is
    # absolute and an explicit cached run may also be requested above 5 GiB.
    def load(path):
        data = read(path)
        if path.name == "plan.json":
            if data["free_before"] < 5 * GIB or type(data["cached_only"]) is not bool:
                raise ValueError("Disk plan")
            if data["cached_only"]:
                windows = read(OUT / "report.json")["windows"]
                for row in data["rows"]:
                    if row["missing"] and windows[row["id"]]["reason"] != "uncached":
                        raise ValueError("Uncached seed processed")
                data = dict(data, cached_only=False)
            elif data["pending"]:
                raise ValueError("Incomplete full replay")
        return data

    ids.configured(first.validate, PRODUCT=PRODUCT, check_fields=check_fields, read=load)(OUT, metrics)
    data = read(OUT / "seeds.json")
    if digest(data["replayed"]) != data["regeneration"] or data["unavailable"] != available():
        raise ValueError("Source evidence")
    selected = [r for r in data["rows"] if not r["excluded"]]
    if data["counts"] != {k: Counter(r["area"] for r in selected if r["pool"] == k) for k in "abc"}:
        raise ValueError("Seed counts")
    if any(r["also_in"] or r["floor_m"] is None or r["area"][-2:] not in ("ID", "WY") for r in selected):
        raise ValueError("Seed scope")
    old = {
        k
        for r in read(first.OUT / "assemblies.json")["rows"]
        for k in r["parcels"]
        if r["area"][-2:] in ("ID", "WY")
    }
    if old.intersection(read(OUT / "assemblies.json")["parcels"]):
        raise ValueError("Wave one overlap")


if __name__ == "__main__":
    if sys.argv[1:] in (["build"], ["build", "--cached-only"]):
        if WORK.exists() and any(WORK.iterdir()):
            raise SystemExit("Use a clean wave-two scratch directory")
        prep()
        cached = "--cached-only" in sys.argv
        replay_all(cached)
        seeds(cached)
        fetch()
        graph()
        run()
        publish()
    elif sys.argv[1:] != ["check"]:
        raise SystemExit("Expected build or check")
    validate()
