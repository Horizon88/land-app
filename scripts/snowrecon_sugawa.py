"""Pinned #504 replay and limited follow-up. No change to the shared screening rules."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import shapely as sh
import snowrecon_honshu_belt_sweep as b

s, a, W = b.s, b.a, b.W
CODE = "15225"
CORE = "HON-SW-3946e2f5"
ADDED = {223712, 222846}
RUN = W / "sugawa"
PINS = "scripts/snowrecon_sugawa_sources.json"


def start():
    b.setup()
    RUN.mkdir(exist_ok=True)
    s.DIRS.insert(0, a.DEM)
    manifest = b.read(b.SOURCES)
    for p in (W / "ski.json", W / "buildings.json"):
        b.require(s.sha(p) == manifest["sources"][p.name])
    return b.read(b.OUT)


def restore(t):
    code = t["code"]
    pins = b.read(b.SOURCES)["sources"]
    for p in (
        b.P / (code + ".lots"),
        W / (code + ".road"),
        W / (code + ".cells"),
        s.K / (code[:2] + ".gis"),
    ):
        b.require(s.sha(p) == pins[p.name])
    town = b.Town(code)
    s.road_tree = lambda: b.roads(code)
    town.info = {v[0]: dict(zip(b.LOT, v[1:])) for v in t["lots"]}
    town.usable = lru_cache(None)(town.usable)
    return town


def evaluator(town):
    heights = lru_cache(None)(lambda i: a.coverage(town.usable(i)))
    parts = lru_cache(None)(lambda i: b.gaps.pieces(town.usable(i)))
    return lambda ids: b.measure_group(town, ids, town.usable, heights, parts)


def neighbours(site):
    return sorted({j for _, j, length, *_ in site["neighbours"] if length >= 10})


def connected(town, ids):
    pool = set(ids)
    reached = {ids[0]}
    while True:
        more = set().union(*(town.adj(i) for i in reached)) & pool - reached
        if not more:
            return reached == pool
        reached.update(more)


def measure_site():
    data = start()
    a.DEM = RUN / "site"
    s.regression([b.read(W / "regression.json")])
    site = next(r for r in data["rows"] if r["site"] == CORE)
    town = restore(next(t for t in data["towns"] if t["code"] == CODE))
    core = site["lot_indices"]
    measure = evaluator(town)
    control = measure(core)
    b.require(all(site[k] == v for k, v in control.items()))
    print("control", control["misses"], flush=True)
    ring = neighbours(site)
    b.require(len(ring) == 5 and ADDED <= set(ring))
    ids = sorted(core + ring)
    b.acquire(s.keys(sh.union_all([town.usable(i) for i in ids]), 17))
    lots = {
        i: dict(所在=town.labels[i]["所在"], 地番=town.labels[i]["地番"], **town.info[i]) for i in ids
    }
    rows = []
    edges = []
    for i in ids:
        town.adj(i)
        edges.extend([i, j, m] for j, m in sorted(town.edges[i].items()) if j in ids and i < j)
    for n in range(1, 6):
        for subset in combinations(ids, n):
            if not ADDED.intersection(subset):
                continue
            if not connected(town, subset):
                r = dict(first_stop="not_connected_at_10m")
            elif not any(lots[i]["role"] == "base" for i in subset):
                r = dict(first_stop="no_base")
            else:
                r = measure(subset)
                if "low" in r:
                    r["low_on_base"] = r["first_stop"] != "low_outside_base"
                if r.get("tier"):
                    poly = sh.union_all([town.usable(i) for i in subset])
                    r.update(
                        routes=b.route_evidence(poly, r),
                        registry="hold",
                        site=CORE,
                        neighbours=[
                            [i, j, length, town.lot(j)["role"]]
                            for i in subset
                            for j, length in sorted(town.edges[i].items())
                            if j not in subset
                        ],
                        access=access_for(sh.union_all(town.gs[list(subset)])),
                    )
            rows.append([subset, r])
    result = dict(edges=edges, lots=lots, core=core, control=control, neighbours=ring, combinations=rows)
    b.write(RUN / "site.tiles", s.DEM)
    b.write(RUN / "site.json", result)
    print(Counter(r["first_stop"] for _, r in rows))


def measure_band():
    data = start()
    a.DEM = RUN / "band"
    s.DIRS.insert(0, RUN / "site")
    rows = []
    stop = None
    for t in data["towns"]:
        indices = [
            i for i, (_, _, r) in enumerate(t["assemblies"]) if r["first_stop"] == "unresolved_near_miss"
        ]
        if not indices:
            continue
        town = restore(t)
        measure = evaluator(town)
        batch = set()
        pending = []

        def flush():
            if batch:
                b.acquire(batch)
            for n in pending:
                key, ids, _ = t["assemblies"][n]
                r = measure(ids)
                if r.get("tier"):
                    print(t["code"], n, r, flush=True)
                rows.append([t["code"], n, key, r])
            batch.clear()
            pending.clear()

        count = len(list(a.DEM.glob("*.png")))
        for n in indices:
            key, ids, _ = t["assemblies"][n]
            if not stop:
                geom = sh.union_all([town.usable(i) for i in ids])
                need = {k for k in s.keys(geom, 17) if not a.existing(k).is_file()}
                if count + len(batch | need) > 6000:
                    stop = "deferred_budget"
                elif a.disk() < 6.5 * 2**20:
                    stop = "deferred_disk"
            if stop:
                flush()
                rows.append([t["code"], n, key, dict(first_stop=stop)])
                continue
            batch.update(need)
            pending.append(n)
            if len(batch) >= 300:
                count += len(batch)
                flush()
        flush()
        print(t["code"], len(rows), Counter(r["first_stop"] for *_, r in rows), flush=True)
        town.usable.cache_clear()
    b.require(len(rows) == 1350)
    b.write(RUN / "band.tiles", s.DEM)
    b.write(RUN / "band.json", rows)


ACCESS = "docs/snowrecon_sugawa_access_staged.json"
ACTIONS = "docs/snowrecon_honshu_actions.csv"
PRIOR = "docs/snowrecon_honshu_tsukioka_actions.csv"
HISTORY = "docs/snowrecon_sugawa_resort_history.json"
CANOPY = "docs/snowrecon_sugawa_canopy.json"


def access_for(poly):
    import snowrecon_access as acc

    d = Path.home() / ".cache/snowrecon/story/access"
    acc.sources(d)
    airports = [(p, v) for country, p, v in acc.airports(d) if country == "JP"]
    places = [(p, v) for country, p, v in acc.towns(d) if country == "JP"]
    point = acc.origin(poly)
    distances = {}
    for label, records, n in [
        ("airstrip", airports, 1),
        ("public", [r for r in airports if r[1][2] == "public"], 2),
        ("airline", [r for r in airports if r[1][5]], 2),
        ("major", [r for r in airports if r[1][6]], 1),
        ("town", places, 3),
        ("50k", [r for r in places if r[1][1] >= 50000], 1),
        ("100k", [r for r in places if r[1][1] >= 100000], 1),
    ]:
        distances[label] = [
            dict(
                km=km,
                point=records[i][0],
                label=records[i][1][1 if label in ("airstrip", "public", "airline", "major") else 0],
            )
            for km, i in acc.nearest(records)(point, n)
        ]
    return dict(centroid=point, method="WGS84 geodesic km from whole-lot centroid", distances=distances)


def check_access(record):
    b.require(set(record) == {"site", "status", "method", "centroid", "distances"})
    b.require(record["site"] == CORE and record["status"] == "story_regen_pending")
    b.require(
        set(record["distances"]) == {"airstrip", "public", "airline", "major", "town", "50k", "100k"}
    )
    from snowrecon_access import distance

    for rows in record["distances"].values():
        b.require(
            rows
            and all(
                set(r) == {"label", "point", "km"}
                and r["km"] == distance(record["centroid"], r["point"])
                for r in rows
            )
        )


def stage():
    data = start()
    site = data["sugawa"]
    town = restore(next(t for t in data["towns"] if t["code"] == CODE))
    poly = sh.union_all(town.gs[site["core"]])
    record = dict(site=CORE, status="story_regen_pending", **access_for(poly))
    check_access(record)
    b.write(Path(ACCESS), s.inputs.stamped(ACCESS, record))
    p = Path(ACTIONS)
    if not p.exists():
        p.write_text(action_text(site))
    check_actions(site)


def action_text(site):
    import csv, io

    buf = io.StringIO()
    buf.write(Path(PRIOR).read_text())
    writer = csv.writer(buf, lineterminator="\n")

    def add(task, office, question, lot="", role="whole site"):
        writer.writerow([task, "魚沼市 須川", lot, role, office, question, "not_sent", "2026-12-31"])

    for i in site["core"]:
        lot = site["lots"][str(i)]
        add(
            "registry",
            "法務局",
            "甲区 権利者区分のみ / 乙区 地上権・分収・地役権",
            lot["地番"],
            lot["role"],
        )
        add("forest", "新潟県", "県有林の該当有無（はい／いいえのみ）", lot["地番"], lot["role"])
    add(
        "town",
        "魚沼市",
        f"Winter maintenance and legal entry for the road {site['control']['road_m']} m away? Any former 越後アクシオム land records?",
    )
    add(
        "visit",
        "site visit",
        "With permission check canopy gaps, avalanche paths, winter entry and former ski-area traces.",
    )
    return buf.getvalue()


def check_actions(site):
    import csv
    from snowrecon_honshu_nishiwaga import STATES

    rows = list(csv.reader(Path(ACTIONS).read_text().splitlines()))
    expected = list(csv.reader(action_text(site).splitlines()))
    b.require(len(rows) == len(expected) and rows[0] == expected[0])
    for row, ref in zip(rows[1:], expected[1:]):
        b.require(
            len(row) == len(ref) and row[:-2] == ref[:-2] and row[-1] == ref[-1] and row[-2] in STATES
        )


def digest(data):
    import hashlib

    return hashlib.sha256(s.ledger.encode(data).encode()).hexdigest()


def check_followup(data):
    site = data["sugawa"]
    band = data["band_140_145"]
    pins = b.read(PINS)
    b.require(digest(site) == pins["site"] and digest(band) == pins["band"])
    original = next(r for r in data["rows"] if r["site"] == CORE)
    b.require(all(original[k] == v for k, v in site["control"].items()))
    expected = [
        list(v)
        for n in range(1, 6)
        for v in combinations(sorted(site["core"] + site["neighbours"]), n)
        if ADDED.intersection(v)
    ]
    b.require(expected == [ids for ids, r in site["combinations"]])
    b.require(site["neighbours"] == neighbours(original) and original["lot_indices"] == site["core"])
    expected = [
        (t["code"], n, key)
        for t in data["towns"]
        for n, (key, _, v) in enumerate(t["assemblies"])
        if v["first_stop"] == "unresolved_near_miss"
    ]
    b.require(len(expected) == 1350 and expected == [(c, n, k) for c, n, k, _ in band])
    for c, n, key, row in band:
        if row["first_stop"] == "no_dem1a":
            b.require("coverage" in row and "tier" not in row)
        b.require("tier" not in row)  # Reopen site review before admitting a new result.


def publish():
    data = start()
    data.pop("_inputs")
    s.regression([b.read(W / "regression.json")])
    b.require(b.read(W / "regression.json") == data["control"])
    site = data["sugawa"] = b.read(RUN / "site.json")
    band = data["band_140_145"] = b.read(RUN / "band.json")
    b.require(not any("tier" in r for *_, r in band))
    prior = b.read(b.SOURCES)["tiles"]
    tiles = {}
    for subdir in ("site", "band"):
        for p in sorted((RUN / subdir).glob("*.png")):
            h = s.sha(p)
            b.require(prior.get(p.name, h) == h)
            tiles[p.name] = h
    for part in ("site", "band"):
        for name, h in b.read(RUN / (part + ".tiles")).items():
            b.require(tiles.get(name, h) == h and prior.get(name, h) == h)
            path = next(
                root / name for root in (RUN / part, RUN / "site", W, *s.DIRS) if (root / name).is_file()
            )
            b.require(s.sha(path) == h)
            tiles[name] = h
    pins = dict(site=digest(site), band=digest(band), tiles=tiles)
    if Path(PINS).exists():
        b.require(b.read(PINS) == pins)
    b.write(Path(PINS), pins)
    b.check(data, b.read(b.SOURCES))
    b.write(Path(b.OUT), s.inputs.stamped(b.OUT, data))


def cleanup():
    b.public_check()
    pins = b.read(PINS)
    for p in (RUN / "band").glob("*.png"):
        b.require(not p.is_symlink() and s.sha(p) == pins["tiles"][p.name])
        p.unlink()


if __name__ == "__main__":
    import sys

    {"stage": stage, "publish": publish, "cleanup": cleanup}[sys.argv[1]]()
