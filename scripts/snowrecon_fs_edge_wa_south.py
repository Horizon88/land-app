"""Southern Washington configuration for the shared forest-edge builder."""

import gzip
import json
from unittest.mock import patch
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
import shapely as sh
from shapely.ops import transform
import snowrecon_fs_edge_corners as e
import snowrecon_pnw_sweep as pnw

W = e.ROOT / ".west/was"
OUT = e.OUT / "wa-south"
read, save = e.read, e.save
SOURCE, FIELDS = pnw.SOURCES["WA"]
BASIS = "contiguity (no owner field)"
original_layers = e.layers
original_inspect = e.inspect_lot


@lru_cache(None)
def layers(st):
    fee, forest, _ = original_layers(st)
    tribes = sh.STRtree([transform(e.xy, g) for g in pnw.tribal().geometries])
    return fee, forest, tribes


def inspect(v, trees):
    d = original_inspect(v, trees)
    if d.get("outcome") == "unverified_strip_class":
        p = e.polygon(transform(e.xy, sh.geometry.shape(v["geometry"])))
        fee = e.clip(trees[0], p.buffer(1).envelope)
        o = d["overlap"]
        d["outcome"] = "public_overlap"
        if o["status"] == "strip" or p.intersection(fee).buffer(-2.5).is_empty:
            _, width = e.rules.public_overlap_ok(p, fee, 5, None)
            o.update(max_width_m=width["max_width_m"], reason=width["reason"])
            if o["max_width_m"] <= 5:
                d["outcome"] = "overlap_strip"
    return d


@lru_cache(None)
def washington():
    return sh.union_all([g for k, (_, g) in pnw.counties().items() if k.startswith("53")])


@lru_cache(None)
def cells(st="wa"):
    fits = read(OUT.parent.parent / "pnw-sweep/fits.json")["rows"]
    result = []
    for r in fits:
        if not r["inside"] or r["floor_m"] is None or r["lat"] >= 47:
            continue
        x, y = r["lon"], r["lat"]
        if washington().intersects(sh.box(x - 0.2, y - 0.16, x + 0.2, y + 0.16)):
            result.append(dict(r, centroid_in_wa=washington().covers(sh.Point(x, y))))
    return sorted(result, key=lambda v: (v["se_m"], v["cell"]))


def parcel(st, ids, compare=False):
    for offset in range(0, len(ids), 120):
        part = ids[offset : offset + 120]
        data = e.query(
            st,
            objectIds=",".join(map(str, part)),
            outFields=FIELDS,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )
        assert sorted(x["properties"]["OBJECTID"] for x in data["features"]) == sorted(part)
        for feat in data["features"]:
            a = feat["properties"]
            identified = pnw.identify("WA", a)
            code, pid = identified or (pnw.county_code(a["COUNTY_NM"]), None)
            county = pnw.counties().get(code, ("unknown",))[0]
            yield dict(
                pid=pid, county=county, basis="contiguity", public=False, geometry=feat["geometry"]
            ), ("contiguity",)


def setup():
    e.guard()
    (W / "wa").mkdir(parents=True, exist_ok=True)
    archive = W / "PADUS4_0_State_WA_GDB.zip"
    if not archive.exists():
        archive.symlink_to(pnw.wa.CACHE / "WA.zip")
    e.SRC = {"wa": (str(W), SOURCE, FIELDS, "")}
    e.W = W
    e.layers = layers
    e.inspect_lot = inspect
    e.cells = cells
    e.parcel = parcel
    e.counties = road_counties
    e.west.counties = lambda: [(k, g) for k, (_, g) in pnw.counties().items() if k.startswith("53")]


def start():
    save(W / "start", e.guard())
    print(e.benchmark(), flush=True)
    e.prep("wa")

    def first(a):
        e.inventory(("wa", a))
        e.classes(("wa", a))

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(first, cells()))


def path(a, ext):
    return W / "wa" / (str(a["cell"]) + "." + ext)


def high():
    e.layers("wa")
    e.jobs(e.screen)
    e.ground()
    e.heights()


def lot(v):
    return v["county"] + ":" + v["pid"]


def rings(a):
    """Four hops from every high corner span every possible connected quintet."""
    dest = path(a, "blocks")
    if dest.exists():
        return
    roots = {lot(v): v for v in read(path(a, "high")) if v["outcome"] == "high_corner"}
    frontier = {k: transform(e.ll, sh.from_wkb(v["shape"])) for k, v in roots.items()}
    seen = set()
    parcels = {}
    shapes = {}
    excluded = {}
    checked = {}
    reached = set(roots)
    counts = []
    invalid = 0
    graph = {}
    for hop in range(4):
        if not frontier:
            break
        e.guard()
        ids = set()
        for g in sh.get_parts(sh.union_all([p.envelope.buffer(0.0001) for p in frontier.values()])):
            args = dict(
                geometryType="esriGeometryEnvelope", inSR=4326, geometry=",".join(map(str, g.bounds))
            )
            n = e.query("wa", **args, returnCountOnly="true")["count"]
            found = set(e.query("wa", **args, returnIdsOnly="true")["objectIds"] or [])
            assert n == len(found)
            counts.append(n)
            ids.update(found)
        for v, _ in parcel("wa", sorted(ids - seen)):
            if not v["pid"] or not v["geometry"]:
                invalid += 1
                continue
            k = lot(v)
            if k in shapes:
                excluded[k] = dict(outcome="duplicate_id")
                continue
            shapes[k] = e.polygon(sh.geometry.shape(v["geometry"]))
            parcels[k] = v
        seen.update(ids)
        graph = e.ob.edges(shapes)
        pending = set(frontier) | {n for k in frontier for n in graph.get(k, ())}
        for k in sorted(pending - checked.keys() - excluded.keys()):
            if k not in parcels:
                excluded[k] = dict(outcome="missing_from_requery")
                continue
            info = inspect(dict(parcels[k], comparable=True), layers("wa"))
            if "shape" in info:
                checked[k] = info
            else:
                excluded[k] = info
        new = (pending & checked.keys()) - reached - excluded.keys()
        reached.update(new)
        frontier = {k: shapes[k] for k in new}
        print(a["cell"], hop, len(seen), len(checked), len(new), flush=True)
    valid = checked.keys() - excluded.keys()
    edges = {k: graph[k] & valid for k in valid}
    groups = []
    remaining = set(roots)
    while remaining:
        k = min(remaining)
        if k not in valid:
            groups.append(dict(roots=[k], reason=excluded[k]["outcome"], basis=BASIS))
            remaining.remove(k)
            continue
        comp = e.ob.component(k, edges, dict.fromkeys(valid, True))
        members = {
            v: dict(checked[v], same=sorted(edges[v]), neighbors=sorted(graph[v])) for v in sorted(comp)
        }
        groups.append(dict(roots=sorted(comp & remaining), lots=members, basis=BASIS))
        remaining -= comp
    save(path(a, "rings"), dict(counts=counts, unique=len(seen), invalid=invalid, excluded=excluded))
    save(dest, groups)


def blocks():
    layers("wa")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(rings, cells()))
    e.ground()


@lru_cache(None)
def road_counties():
    return [(k, transform(e.xy, g)) for k, (_, g) in pnw.counties().items() if k.startswith("53")]


def route(a):
    out = []
    for b in read(path(a, "blocks")):
        gs = {k: sh.from_wkb(v["shape"]) for k, v in b.get("lots", {}).items()}
        props = {k: (g, e.distance(g)) for k, g in gs.items()}
        ids = []
        for keys in e.active_groups(b):
            if len(keys) > 3:
                break
            r = e.site("wa", a, keys, props)
            ids.append(r["snowrecon_id"])
            print(a["cell"], len(ids), r["tier"], r.get("return_m"), flush=True)
        out.append(ids)
    save(path(a, "run"), out)


def routes():
    road_counties()
    e.mosaics()
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(route, cells()))


def known():
    with patch.object(e, "RELATED", ()), patch.object(e, "OUT", OUT):
        e.known()


def publish():
    """Zero-yield closure. Stop if a root needs a new lidar evaluation."""
    base = "b504f01ab6e43d07bb5cca3908ade180171e973c"
    prior = read(W / "known")
    roots = {k for a in cells() for b in read(path(a, "blocks")) for k in b["roots"]}
    if any(k.split(":")[1] not in prior for k in roots):
        raise RuntimeError("Unreported root requires the shared lidar and card pipeline")
    source = W / "publish"
    source.mkdir(exist_ok=True)
    # The shared resolver requires a reason for every unmeasured passing layout.
    # These are deduplicated before lidar, so never expose a window or pending check.
    skips = {
        r["snowrecon_id"]: (None, dict(reason="previously reported lot"))
        for r in e.catalog_rows()
        if r["tier"] in ("pass", "steep_review")
    }
    with patch.object(e, "OUT", source):
        cards, _ = e.assemble("wa", skips, prior)
    assert not cards
    entries = json.loads(gzip.decompress((source / "wa.ledger.json.gz").read_bytes()))
    for entry in entries:
        entry["rings"] = read(path(entry["fit"], "rings"))
        for r in [*entry["parcels"], *entry["rings"]["excluded"].values()]:
            if "overlap" in r:
                o = r["overlap"]
                o["depth_status"] = o["status"]
                o["status"] = "strip" if r["outcome"] == "overlap_strip" else "boundary_review"
        for b in entry["blocks"]:
            b["known_roots"] = {k: prior[k.split(":")[1]] for k in b["roots"]}
            b["larger_layouts"] = "All extensions retain a reported high corner. No new site possible."
        entry["layouts"].sort(key=lambda r: (r["block_id"], len(r["lots"]), r["snowrecon_id"]))
        for row in entry["layouts"]:
            assert row["known_lots"] and row["outcome"] == "known_site_variant"
            for key in ("window", "missing_cells", "check", "reason"):
                row.pop(key, None)
            row.update(tier="known_site_variant", lidar_class="not checked (known lot)")
    save(OUT.parent / "wa-south.json", dict(rows=cards))
    raw = json.dumps(entries, separators=(",", ":"), allow_nan=False).encode()
    (OUT.parent / "wa-south.ledger.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    meter = e.Meter()
    meter.charge(0)
    stats = dict(totals=e.stats(entries), cells={x["fit"]["cell"]: e.stats([x]) for x in entries})
    save(
        OUT / "report.json",
        dict(
            states=dict(wa=stats),
            base=base,
            benchmark=e.benchmark(),
            basis=BASIS,
            limitation="No owner field. Contiguity cannot establish common ownership. All high corners previously reported.",
            distinct_high_corners=sorted(roots),
            parcel_service=SOURCE,
            fields=FIELDS,
            disk=dict(start=read(W / "start"), end=e.guard()),
            lidar=dict(vars(meter), limit=e.LIMIT),
        ),
    )
    save(OUT / "plan.json", dict(remaining_cells=[], retry=[], completed=[a["cell"] for a in cells()]))
    save(
        OUT / "handoff_dd.json",
        dict(
            sites=[],
            defaults=dict.fromkeys(
                ("owner_type", "land_swap", "deed_limits", "easement_map", "winter_road", "sale_status"),
                "unknown",
            ),
        ),
    )
    print(stats["totals"])


if __name__ == "__main__":
    setup()
    start()
    high()
    blocks()
    routes()
    known()
    publish()
