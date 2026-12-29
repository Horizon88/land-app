"""Run 115. AMX geometry-only survey, never an identity or lookup source."""

import argparse, gzip, hashlib, os, shutil, time, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import mapbox_vector_tile
import shapely as sh
from pmtiles.reader import Reader
import snowrecon_view_clear_dem1a as native
from snowrecon_outlines import xyz, mvt_shape, ring_ll
from snowrecon_view_first import b, c, inputs, require, fringe, bst, resorts
from snowrecon_view_clear_dem1a import view, previous

TOWNS = "共和町 黒松内町 寿都町 古平町 神恵内村 泊村 積丹町 札幌市".split()
AMX = inputs.PARCEL_SOURCES["amx2024"]["url"]
CAP = 300_000_000
ROOT = inputs.ROOT


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


gsi = native.allowed


def allowed(url):
    if url != AMX:
        gsi(url)


def read(a, n):
    view.space()
    for i in range(4):
        try:
            req = urllib.request.Request(
                AMX, headers={"Range": f"bytes={a}-{a + n - 1}"}
            )
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read(n + 1)
                if (
                    r.status == 206
                    and len(data) == n
                    and r.headers["Content-Range"].startswith(f"bytes {a}-{a + n - 1}/")
                ):
                    return data
        except OSError:
            pass
        if i < 3:
            time.sleep(2**i)
    raise RuntimeError(f"AMX range failed {a} {n}")


def tiles(g, z):
    l, t = xyz(g.bounds[3], g.bounds[0], z)
    r, d = xyz(g.bounds[1], g.bounds[2], z)
    return [f"{z}/{x}/{y}" for x in range(l, r + 1) for y in range(t, d + 1)]


def census():
    lifts = inputs.cached_payload(inputs.VIEW_FIRST)["lifts"]
    result = {}
    for town, cells in view.cells(TOWNS).items():
        records = []
        for k, margin in cells.items():
            g = b.cell(k)
            km = {
                name: b.core.hav_km((g.centroid.y, g.centroid.x), v["point"][::-1])
                for name, v in lifts.items()
            }
            records.append(dict(mesh=k, margin_cm=margin, km=km, amx=tiles(g, 16)))
        result[town] = sorted(
            records,
            key=lambda r: (
                r["km"]["niseko"],
                r["km"]["rusutsu"] if town == "札幌市" else 0,
                -r["margin_cm"],
                r["mesh"],
            ),
        )
    return result


class Archive:
    def __init__(self, folder):
        self.folder = folder
        self.size = 0
        self.pins = {}
        self.ranges = {}

        @lru_cache(None)
        def directory(a, n):
            if self.offset and a >= self.offset:
                return a, n
            data = read(a, n)
            self.ranges[f"{a}:{n}"] = digest(data)
            return data

        self.offset = 0
        self.reader = Reader(directory)
        head = self.reader.header()
        self.offset = head["tile_data_offset"]
        meta = self.reader.metadata()
        self.fields = sorted(meta["vector_layers"][0]["fields"])
        require(
            head["max_zoom"] == 16
            and meta["vector_layers"][0]["id"] == "fude"
            and "筆ID" not in self.fields,
            "AMX changed",
        )

    def path(self, key):
        return self.folder / key.replace("/", "-")

    def get(self, keys):
        blocks = []
        for k in dict.fromkeys(keys):
            if k in self.pins:
                continue
            address = self.reader.get(*map(int, k.split("/")))
            if address is None:
                self.pins[k] = None
            else:
                blocks.append((*address, k))
        groups = []
        for a, n, k in sorted(blocks):
            if (
                not groups
                or a - groups[-1][1] > 32768
                or a + n - groups[-1][0] > 2_000_000
            ):
                groups.append([a, a + n, []])
            groups[-1][1] = a + n
            groups[-1][2].append((a, n, k))
        if sum(n for _, n, _ in blocks) + self.size > CAP:
            return False
        with ThreadPoolExecutor(4) as pool:
            for (start, end, parts), raw in zip(
                groups, pool.map(lambda v: read(v[0], v[1] - v[0]), groups)
            ):
                for a, n, k in parts:
                    data = raw[a - start : a + n - start]
                    self.path(k).write_bytes(data)
                    self.size += n
                    self.pins[k] = digest(data)
        return True

    def features(self, key):
        if self.pins[key] is None:
            return
        z, x, y = map(int, key.split("/"))
        layer = mapbox_vector_tile.decode(
            gzip.decompress(self.path(key).read_bytes()),
            default_options={"y_coord_down": True},
        )["fude"]
        require(layer["extent"] == 4096, "AMX extent")
        for f in layer["features"]:
            g = mvt_shape(f["geometry"], z, x, y)
            if g and not g.is_empty:
                yield f["properties"], g if g.is_valid else g.buffer(0)


def parcels(archive, rows, boundary):
    # Follow buffered fragments beyond the cell cover. Use attributes only to
    # distinguish overlapping fragments locally. Never export their values.
    area = sh.union_all([b.cell(r["mesh"]) for r in rows])
    sh.prepare(area)
    keys = list(dict.fromkeys(k for r in rows for k in r["amx"]))
    pieces = defaultdict(dict)
    active = set()
    seen = set()
    while keys:
        require(archive.get(keys), "AMX byte cap")
        for k in keys:
            for p, g in archive.features(k):
                tag = tuple(sorted(p.items()))
                pieces[tag].setdefault(k, []).append(g)
                if area.intersects(g):
                    active.add(tag)
        seen.update(keys)
        # A buffered feature may lead to an earlier tile. Revisit the
        # entire active tag, including pieces discovered before activation.
        keys = sorted(
            {
                key
                for tag in active
                for gs in pieces[tag].values()
                for g in gs
                for key in tiles(g, 16)
            }
            - seen
        )
    lots = {}
    partial = 0
    for tag in sorted(active):
        gs = [g for group in pieces[tag].values() for g in group]
        for g in sh.get_parts(sh.union_all(gs)):
            if (
                g.geom_type != "Polygon"
                or not area.intersects(g)
                or not boundary.covers(g.representative_point())
            ):
                continue
            # Each occupied core tile must have its own contributor. A clipped
            # fragment extending into a missing neighbour isn't a whole lot.
            if any(
                k not in pieces[tag]
                for k in tiles(g, 16)
                if g.intersection(tile_box(k)).area > 0
            ):
                partial += 1
                continue
            lots[c.digest(g)] = g
    return lots, partial, sorted(seen)


@lru_cache(None)
def tile_box(k):
    z, x, y = map(int, k.split("/"))
    return sh.box(*sum((list(p) for p in ring_ll([(0, 4096), (4096, 0)], z, x, y)), []))


def grow(groups, edges):
    return sorted(
        {
            tuple(sorted((*group, j)))
            for group in groups
            for i in group
            for j in edges[i]
            if j not in group
        }
    )


def distance(g, roads):
    crs = b.core.local_crs(g)
    shape = b.core.to_metres(g, crs)
    near = []
    for tree in roads:
        parts = tree.geometries.take(tree.query(g.envelope.buffer(0.025)))
        if len(parts):
            near.append(float(sh.distance(shape, b.core.to_metres(parts, crs)).min()))
    return min(near, default=None)


def excluded():
    def polygons(x):
        if isinstance(x, list):
            for v in x:
                yield from polygons(v)
        elif isinstance(x, dict):
            if x.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in x:
                yield sh.geometry.shape(x)
            else:
                for v in x.values():
                    yield from polygons(v)

    return sh.STRtree([g for path in EXCLUDE for g in polygons(b.read(path))])


EXCLUDE = (
    inputs.BATCH,
    inputs.DECISIONS,
    inputs.CURRENT_CARDS,
    inputs.RESUME,
    inputs.NISEKO_SEARCH,
    inputs.FRINGE,
    inputs.FURANO_ROADS,
    inputs.CANDIDATE_BOOK,
    inputs.WHOLELOT,
    inputs.CAPACITY_NEW_SITES,
    inputs.RANKOSHI_RESUME,
    inputs.VIEW_FIRST,
    inputs.BACKLOG_105,
    inputs.BACKLOG_106,
    inputs.VIEW_CLEAR,
)


def overlap(g, tree):
    return any(g.intersection(tree.geometries[i]).area > 0 for i in tree.query(g))


def layers(bounds):
    mask = sh.union_all([g.envelope.buffer(0.04) for g in bounds.values()])
    sh.prepare(mask)
    roads = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: roads(mask=mask)):
        idx = b.layers(mask)
    extra, pins = view.road_index(idx[4])
    return idx, b.ski_index(), extra, pins


def boundaries():
    parts = defaultdict(list)
    for f in b.scan.boundaries():
        name = f["properties"]["N03_004"]
        if name in TOWNS and (name != "泊村" or "後志" in f["properties"]["N03_002"]):
            parts[name].append(sh.make_valid(sh.geometry.shape(f["geometry"])))
    return {name: sh.union_all(parts[name]) for name in TOWNS}


def inventory(lots, idx, pistes, prior):
    gs = list(lots.values())
    ok, _ = b.filter_lots(gs, *idx[:2])
    keep = {}
    for i in ok:
        g = gs[i]
        if (
            not b.ski_overlap(g, pistes)
            and b.status(g, idx) in ("none", "notice")
            and not overlap(g, prior)
        ):
            keep[c.digest(g)] = g
    ids = list(keep)
    edges = {i: set() for i in ids}
    for a, z in b.graph(list(keep.values()), idx[-1]):
        edges[ids[a]].add(ids[z])
        edges[ids[z]].add(ids[a])
    return keep, edges


def prefilter(group, lots, roads):
    g = sh.union_all([lots[k] for k in group])
    ha = b.core.to_metres(g, b.core.local_crs(g)).area / 10000
    if ha < 3:
        return None, None
    relief, _ = c.coarse(g)
    road = distance(g, roads) if relief is not None and relief >= 150 else None
    gate = (
        "coarse_void"
        if relief is None
        else "coarse_relief"
        if relief < 150
        else "coarse_road"
        if road is None or road > 1500
        else "ready"
    )
    return dict(
        lot_count=len(group), lots=group, ha=ha, coarse_m=relief, near_m=road, gate=gate
    ), g


class Budget(native.Budget):
    def __init__(self, limit, folder):
        super().__init__({}, limit, folder)
        self.components = float("inf")

    def cached_or_fetch(self, key):
        path = view.native_path(key)
        if path.is_file() and path.stat().st_size and key not in self.controls:
            return path.read_bytes()
        return native.fetch(key)


def measure(row, g, base, idx, pistes, budget, terrain, prior):
    from snowrecon_preview_search import Search

    name = row["town"]
    budget.missing.clear()
    row["keys"] = view.keys(g)
    if b.seam_overlap([v[0] for v in base], b.core.local_crs(g)):
        row.pop("keys")
        row.update(gate="geometry")
        return
    if not budget.reserve(c.tiles(g)):
        row.update(gate="pending", missing=sorted(budget.missing))
        return
    policy = dict(
        inputs.policy(preview=True, source="G02-22"), regions={"Shiribeshi": "v1"}
    )
    stats, review = Counter(), {}
    registry = name in b.VERIFY_TOWNS
    detail = dict(region="Shiribeshi", lane="verify-doyu" if registry else "component")
    result = bst.evaluate(
        name,
        base,
        [],
        idx,
        pistes,
        stats,
        trim=detail,
        review=review,
        policy=policy,
        component=dict(graded=True),
        road_tiles={},
        reserve=lambda window: budget.reserve(c.tiles(window), 0),
    )
    row.update(gate=c.reason(stats), **detail)
    m = review.get("metrics", {})
    row["graded"] = m.get("graded_1a")
    if "road" in review:
        row["road_m"] = review["road"]
    if row["gate"] == "road" and c.natural(m):
        runner = Search.__new__(Search)
        runner.budget = budget
        runner.policy = policy
        roads = fringe.plus_roads(idx, g, {})
        result = runner.restation(name, row, base, g, roads, "Shiribeshi", m)
    if row["gate"] == "limit":
        row.update(gate="pending", missing=sorted(budget.missing))
    if not result:
        return
    require(
        m["coverage_ratio"] == 1 and m["relief_1a"] >= 150 and not m["sustained_1a"],
        "terrain",
    )
    needs = fringe.resume.needs(c.natural(m), bool(result["lift"]), None, registry) + [
        "moj2026_audit"
    ]

    def loader(x, y, z):
        if f"{z}/{x}/{y}" in budget.verified:
            return budget.load(x, y, z)

    targets = {k: t["point"] for k, t in prior["targets"].items()}
    low = result["low"]
    row.update(
        gate="pending_moj",
        lane="pending_moj",
        needs=needs,
        point=low,
        cat_km=result["cat"]["cat_route_km"],
        view=previous.viewpoints(g, loader, terrain, targets),
        both=b.floor(name, low, region="Shiribeshi", version="v1", source="G02-12")
        == "pass",
        km={
            k: b.core.hav_km(low[::-1], v["point"][::-1])
            for k, v in prior["lifts"].items()
        },
    )


def rank(r):
    return (
        r["lot_count"],
        len(r["needs"]),
        *(
            k not in r["view"]["clear"]
            for k in ("yotei", "niseko", "rusutsu", "furano")
        ),
        not r["both"],
        *(r["km"][k] for k in ("niseko", "rusutsu", "furano")),
        r["cat_km"] * 100 / r["relief_1a"],
        r["road_m"],
        r["steep"],
        r["lots"],
    )


def extend(r):
    return max(r.get("median") or 0, r.get("graded") or 0) >= 130


def survey(folder, limit):
    import pmtiles.reader as pm

    budget = Budget(limit, folder)
    budget.controls = inputs.cached_payload(inputs.VIEW_CLEAR)["preflight"]["controls"]
    budget.acquire(budget.controls)
    require(len(budget.verified) == 3, "GSI control")
    archive = Archive(folder)
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    terrain = view.Terrain(folder)
    bounds = boundaries()
    prior_tree = excluded()
    cells = census()
    print("Preflight OK. Loading pinned layers", flush=True)
    idx, pistes, roads, pins = layers(bounds)
    rows = []
    towns = {}
    shapes = {}
    with (
        patch.object(
            pm, "deserialize_directory", lru_cache(128)(pm.deserialize_directory)
        ),
        patch.object(b.scan, "mosaic", terrain.stitch),
        patch.object(resorts, "tile", terrain.tile),
        patch.object(b.lidar, "load", budget.load),
        patch.object(b.scan, "gsi_road_index", lambda *a, **k: roads[1]),
    ):
        for name, records in cells.items():
            view.space()
            raw, partial, cover = parcels(archive, records, bounds[name])
            lots, edges = inventory(raw, idx, pistes, prior_tree)
            print(name, len(raw), len(lots), len(cover), flush=True)
            town = towns[name] = dict(
                cells=records,
                cover=cover,
                whole=len(raw),
                partial=partial,
                eligible=len(lots),
                counts={},
            )
            groups = [(k,) for k in lots]
            crs = b.core.local_crs(bounds[name])
            areas = {k: b.core.to_metres(g, crs).area for k, g in lots.items()}
            ordered = [b.cell(r["mesh"]) for r in records]
            tree = sh.STRtree(ordered)
            first = {
                k: min(tree.query(g, predicate="intersects")) for k, g in lots.items()
            }
            # A larger set sharing a retained lot always loses the first
            # rank key. Only prune after all ties at the smaller size resolve.
            winners = []
            for n in range(1, 6):
                smaller = sh.STRtree(winners)
                stage = []
                passed = []
                count = Counter()
                for group in sorted(
                    groups, key=lambda x: (min(first[i] for i in x), x)
                ):
                    if sum(areas[i] for i in group) < 29900:
                        continue
                    view.space()
                    row, g = prefilter(group, lots, roads)
                    if not row:
                        continue
                    row.update(
                        town=name, mesh=records[min(first[i] for i in group)]["mesh"]
                    )
                    if row["gate"] == "ready" and overlap(g, smaller):
                        row["gate"] = "smaller_find"
                    if row["gate"] == "ready":
                        measure(
                            row,
                            g,
                            [(lots[k], {}, None) for k in group],
                            idx,
                            pistes,
                            budget,
                            terrain,
                            prior,
                        )
                        if row["gate"] != "geometry" and count[row["gate"]] % 100 == 0:
                            print(
                                name, n, row["gate"], len(budget.manifest), flush=True
                            )
                    if row["gate"] == "pending_moj":
                        stage.append((row, g))
                    if n == 3 and extend(row):
                        passed.append(group)
                    count[row["gate"]] += 1
                    rows.append(row)
                    for k in group:
                        shapes[k] = sh.geometry.mapping(lots[k])
                for candidate, footprint in sorted(
                    stage, key=lambda pair: rank(pair[0])
                ):
                    if not overlap(footprint, sh.STRtree(winners)):
                        winners.append(footprint)
                town["counts"][str(n)] = dict(count)
                print(name, n, len(groups), count, flush=True)
                if n < 5:
                    source = passed if n == 3 else groups
                    if n >= 3:
                        # Never expand a core that is already represented.
                        taken = sh.STRtree(winners)
                        source = [
                            group
                            for group in source
                            if not any(overlap(lots[k], taken) for k in group)
                        ]
                    groups = grow(source, edges)
    terrain.account()
    finds = []
    claimed = []
    for row in sorted((r for r in rows if r["gate"] == "pending_moj"), key=rank):
        g = sh.union_all([sh.geometry.shape(shapes[k]) for k in row["lots"]])
        if overlap(g, sh.STRtree(claimed)):
            row.update(gate="alternative")
            continue
        claimed.append(g)
        finds.append(row)
    for name, town in towns.items():
        for n in town["counts"]:
            town["counts"][n] = dict(
                Counter(
                    r["gate"]
                    for r in rows
                    if r["town"] == name and r["lot_count"] == int(n)
                )
            )
    # Exclusions must also hold in the final cross-town ranking.
    for row in rows:
        if row["gate"] == "smaller_find":
            shape = sh.union_all([sh.geometry.shape(shapes[k]) for k in row["lots"]])
            require(
                any(
                    f["lot_count"] < row["lot_count"] and g.intersection(shape).area > 0
                    for f, g in zip(finds, claimed)
                ),
                "rank exclusion",
            )
    return dict(
        preflight=dict(
            header=206,
            controls={k: 200 for k in budget.controls},
            hosts=["data.source.coop", "cyberjapandata.gsi.go.jp"],
            concurrency=4,
        ),
        basis="AMX 2024 (unaudited) · geometry-only, MOJ 2026 identity pending",
        town_order=TOWNS,
        towns=towns,
        rows=rows,
        shapes=shapes,
        finds=finds,
        manifest=budget.manifest,
        coarse=terrain.pins,
        roads=pins,
        peak_bytes=terrain.peak,
        amx_bytes=archive.size,
        amx=archive.pins,
        ranges=archive.ranges,
        controls=budget.controls,
        fields=archive.fields,
        lot_policy=dict(pitch_max_lots=9, source="Edmund 2026-12-29 19:03 ICT"),
        pins=[
            "842185dcd84e4ffd0cde048795d2e6d54ef82c62",
            "fcc8e22f8a868d952c70e6213214f615f44d1b79",
        ],
    )


def packet(rows):
    return "lot_count,town,geometry_sha256,lane,needs,basis\n" + "".join(
        f"{r['lot_count']},{r['town']},{'+'.join(r['lots'])},pending_moj,{'+'.join(r['needs'])},AMX 2024 (unaudited) geometry only\n"
        for r in rows
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-lots", type=int, choices=[3], default=3)
    parser.add_argument("--max-new-tiles", type=int, default=2500)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 2500, "tile cap")
    folder = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr115"))
    view.space()
    folder.mkdir(mode=0o700)
    try:
        with (
            patch.object(b.core, "transformer", lru_cache(32)(b.core.transformer)),
            patch.object(native, "allowed", allowed),
            native.guarded(),
        ):
            data = survey(folder, args.max_new_tiles)
            (ROOT / inputs.RING115_CSV).write_text(packet(data["finds"]))
            (ROOT / inputs.RING115).write_text(
                fringe.encode(inputs.stamped(inputs.RING115, data))
            )
    finally:
        shutil.rmtree(folder)


if __name__ == "__main__":
    main()
