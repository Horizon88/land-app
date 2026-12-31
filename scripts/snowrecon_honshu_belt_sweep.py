"""Whole MOJ lots in Chubu. Only DEM1A can support a terrain verdict.

Run control, cells, replay, layers, grow, fine, publish, check and cleanup in order
in separate processes. Only cells, precache, grow and fine can fetch GSI tiles. Publication
is offline and checks the fixed inventory of terrain hashes before replacing data.
"""

from functools import lru_cache
from collections import Counter, defaultdict
from pathlib import Path
import shapely as sh
import time
import snowrecon_honshu_dem5a as gaps
import snowrecon_honshu_amx as a

s = a.s
b = s.belt
P = s.rules.P1
W = P.parent.parent / "honshu-belt-sweep"
pins = s.read(b.SOURCES)
arcs = {n[:5]: n for n in pins if n.endswith("-2026.zip") and not n.startswith("06")}
prefs = sorted({c[:2] for c in arcs})
read, write = s.read, s.write


@lru_cache(1)
def roads(code):
    return sh.STRtree(s.core.to_metres(b.road_index(code).geometries, 32654))


def setup():
    W.mkdir(exist_ok=True)
    s.DIRS.append(s.ROOT)
    a.WORK = s.ROOT = W
    s.guard()
    a.DEM = W / "dem"
    s.CODES = sorted(arcs)
    s.configure()
    b.PREFS = prefs
    b.CACHE = W
    s.g.c.DIR = P
    b.region = lambda code: "chubu"
    s.g.D = s.K
    s.surface = a.surface
    s.core.transformer = lru_cache(32)(s.core.transformer)
    s.KNOWN.update({n: v["sha256"] for n, v in pins.items() if "sha256" in v})
    s.acquire = acquire
    import snowrecon_kokuyu2025 as forest

    raw = s.g.forest

    @lru_cache(1)
    def projected(pref):
        tree, flags = raw(pref)
        # #439 uses plane X internally. The Chubu indexes are in VII / VIII.
        return sh.STRtree(s.core.to_metres(tree.geometries, 6678, source=forest.crs(pref))), flags

    s.g.forest = projected
    original = s.g.national

    def forest_check(pref, geometry, detail=False):
        # Avoid a nationwide nearest-distance search when only a 10 m exclusion matters.
        if detail and not len(
            s.g.forest(pref)[0].query(s.core.to_metres(geometry, 6678), predicate="dwithin", distance=10)
        ):
            return dict(overlap_m2=0.0, depth_upper_m=0.0, contract_10m=False)
        return original(pref, geometry, detail)

    s.g.national = forest_check


def acquire(keys):
    missing = [k for k in sorted(set(keys)) if not a.existing(k).is_file()]
    if missing:
        a.fetch(missing, False)


def cells():
    for c, n in arcs.items():
        s.link(P / n, n, pins[n]["sha256"])
    for n, v in pins.items():
        if (
            n.startswith(("A10", "A11", "A12", "A13", "A15", "W01", "W09", "N03", "chubu"))
            and not "_06_" in n
        ):
            s.link(next(d / n for d in s.DIRS if (d / n).is_file()), n, v["sha256"])
    for c in arcs:
        path = P / (c + ".road")
        s.link(path, path.name, s.sha(path))
    records = s.cells()
    for c in arcs:
        print(c, b.borders(c[:2])[0][c], flush=True)
        s.road_tree = lambda: roads(c)
        rows = s.cell_checks(c, records[c])
        write(W / (c + ".cells"), rows)
    write(W / "cellpins", dict(sources=s.PINS, tiles=s.DEM))
    national_cells()


def national_cells():
    for c in arcs:
        rows = read(W / (c + ".cells"))
        tree = s.g.forest(c[:2])[0]
        for k, r in rows.items():
            if r["stop"] == "qualified":
                g = s.core.to_metres(s.climate.mesh_cell(k), 6678)
                if not len(tree.query(g)):
                    continue
                gis = s.overlap(g, tree)
                if not gis.area:
                    continue
                uncovered = g.difference(gis)
                if uncovered.is_empty or s.overlap(s.climate.mesh_cell(k), s.layer(c[:2], "08")).covers(
                    s.core.from_metres(uncovered, 6678)
                ):
                    r["stop"] = "national_gis"
        write(W / (c + ".cells"), rows)
        print(c, Counter(r["stop"] for r in rows.values()), flush=True)


def layers():
    import osmium
    from unittest.mock import patch

    # Redirect the four northern prefecture lookups just for #439's extent.
    borders = b.borders
    equivalents = dict(zip(("02", "03", "05", "06"), prefs))
    with patch.object(b, "borders", lambda p: borders(equivalents[p])):
        s.ski()
    path = W / "chubu.pbf"
    if s.sha(path) != pins[path.name]["sha256"]:
        raise ValueError(path)
    boxes = sh.STRtree([sh.box(*g.bounds) for pref in prefs for g in borders(pref)[1].values()])
    fac = osmium.geom.WKBFactory()
    layers = {"building": [], "residential": []}
    stream = (
        osmium.FileProcessor(path)
        .with_locations()
        .with_areas()
        .with_filter(osmium.filter.KeyFilter("building", "landuse"))
    )
    gaps = []
    for f in stream:
        if f.tags.get("building") not in (None, "no"):
            kind = "building"
        elif f.tags.get("landuse") == "residential":
            kind = "residential"
        else:
            continue
        if f.is_area():
            try:
                geom = sh.make_valid(sh.from_wkb(fac.create_multipolygon(f)))
            except RuntimeError:
                gaps.append([kind, f.id])
                continue
        elif f.is_node() and kind == "building":
            geom = sh.Point(f.location.lon, f.location.lat)
        else:
            continue
        if len(boxes.query(geom)):
            layers[kind].append(geom.wkb_hex)
    write(W / "invalid.json", gaps)
    write(W / "buildings.json", layers)


class Town(s.Town):
    height = a.ScreenTown.height

    def lot(self, i):
        if i not in self.info:
            if i in getattr(self, "land_cache", {}):
                d = self.info[i] = self.land_cache[i]
            else:
                d = super().lot(i)
            if d["role"] in ("base", "ski_through"):
                d.update(a.built(self.gs[i]))
                if d["buildings"] and d["residential_m2"]:
                    d["role"] = "subdivision"
        return self.info[i]

    def prescreen(self, i):
        ring = {i} | self.adj(i)
        width = self.extent(ring)
        gap = any(v["missing"] or not v["pixels"] for v, _ in map(self.height, ring))
        return dict(
            span_m=width,
            provisional=gap,
            stop="grow" if (width or 0) >= 145 else "dem_gap" if gap or width is None else coarse_stop(width),
        )


def order(c):
    cells = read(W / (c + ".cells"))
    return min(
        [(-x["snow22"], x["road_m"], c) for x in cells.values() if x["stop"] == "qualified"],
        default=(0, 0, c),
    )


def growth(c):
    n = c + ".lots"
    expected = s.KNOWN.get(n)
    if expected and s.sha(P / n) != expected:
        raise ValueError(n)
    t = Town(c)
    if (W / (c + ".land")).exists():
        t.land_cache = {int(i): r for i, r in read(W / (c + ".land")).items()}
    if (W / (c + ".coarse")).exists():
        cache = read(W / (c + ".coarse"))
        t.edges = {int(i): {int(j): v for j, v in edges.items()} for i, edges in cache["edges"].items()}
        t.heights = {int(i): v for i, v in cache["heights"].items()}
        s.DEM.update(cache["tiles"])
    eligible = s.roots(t)
    q = read(W / (c + ".cells"))
    ranks = [(-v["snow22"], v["road_m"]) for v in q.values() if v["stop"] == "qualified"]
    groups = {}
    attempts = {}

    def priority(i):
        return min(ranks[j] for j in t.hits[i]), i

    ring2 = set()
    for i, r in eligible.items():
        if r["stop"] == "grow":
            for j in t.adj(i):
                ring2.update(t.adj(j))
    acquire(k for i in ring2 for k in s.keys(t.gs[i], 15))
    for rank, i in enumerate(sorted(eligible, key=priority)):
        r = eligible[i]
        r["order"] = rank
        if r["stop"] != "grow":
            continue
        options, counts, dist = s.grow(t, i)
        links = [groups.setdefault(ids, len(groups)) for ids in options]
        attempts[i] = [links, counts, sorted(dist.items())]
    for i in list(t.edges):
        for j in t.edges[i]:
            t.lot(j)
    print(c, len(groups), "assemblies", flush=True)
    write(
        W / (c + ".growth"),
        dict(
            info=t.info,
            heights=t.heights,
            edges=t.edges,
            eligible=eligible,
            attempts=attempts,
            groups=list(groups),
        ),
    )
    write(W / (c + ".extra"), s.DEM)


def grow_all():
    for c in sorted(arcs, key=order):
        path = W / (c + ".cells")
        if not path.exists():
            raise FileNotFoundError(path)
        if not (W / (c + ".growth")).exists() and order(c)[0]:
            print("start", c, flush=True)
            growth(c)


def replay():
    for c in ("20206", "20485"):
        write(W / (c + ".src"), [arcs[c], pins[arcs[c]]])
        b.extract(c)
        if s.sha(W / (c + ".lots")) != s.sha(P / (c + ".lots")):
            raise ValueError(c)


def control():
    from unittest.mock import patch

    a.offline()
    regression = s.regression

    def record(rows):
        regression(rows)
        write(W / "regression.json", rows[0])

    with patch.object(s, "write", lambda p, d: write(W / p.name, d)), patch.object(
        s, "regression", record
    ):
        s.control()


def diagnostic(cm):
    return s.climate.verdict(cm, 158.5, 11.45)


def fine(c):
    deadline = time.monotonic() + 2700
    t = Town(c)
    s.road_tree = lambda: roads(c)
    d = read(W / (c + ".growth"))
    t.info = {int(i): v for i, v in d["info"].items()}
    t.heights = {int(i): v for i, v in d["heights"].items()}
    usable = lru_cache(None)(t.usable)
    coverage = lru_cache(None)(lambda i: a.coverage(usable(i)))
    pieces = lru_cache(None)(lambda i: gaps.pieces(usable(i)))
    rows = []
    pending = []
    new = set()
    keys = set()

    def flush():
        if not pending:
            return
        if time.monotonic() >= deadline:
            pending.clear()
            return
        missing = {k for k in keys if not a.existing(k).is_file()}
        new.update(missing)
        if len(new) > 8000:
            raise ValueError("tile cap")
        acquire(missing)
        keys.clear()
        for n in pending:
            if time.monotonic() >= deadline:
                break
            ids = d["groups"][n]
            r = a.measure(t, ids, usable, coverage)
            if r["first_stop"] == "no_dem":
                parts = defaultdict(list)
                for i in ids:
                    for k, v in pieces(i).items():
                        parts[k].append(v)
                r.update(first_stop="no_dem1a", coverage=gaps.breakdown(parts))
            if "cell" in r:
                r["regional_v2"] = diagnostic(r["snow_g02_22_cm"])
            if r.get("tier"):
                print("candidate", c, n, ids, r, flush=True)
            rows[n] = r
        pending.clear()
        print(c, len(rows), len(new), Counter(v["first_stop"] for v in rows), flush=True)

    for n, ids in enumerate(d["groups"]):
        width = t.extent(ids)
        if (
            width is not None
            and width < 145
            and all(h["pixels"] and not h["missing"] for h, _ in map(t.height, ids))
        ):
            rows.append(dict(first_stop=coarse_stop(width), span_m=width))
            continue
        rows.append(dict(first_stop="deferred_budget", reason="time"))
        if time.monotonic() >= deadline:
            continue
        poly = sh.union_all([usable(i) for i in ids])
        needed = set(s.keys(poly, 17))
        if (
            len(new) + len(keys) + len(needed) > 8000
            and len(new) + sum(not a.existing(k).is_file() for k in keys | needed) > 8000
        ):
            rows[n]["reason"] = "tiles"
            continue
        keys.update(needed)
        pending.append(n)
        if len(keys) >= 200 or len(pending) >= 250:
            flush()
    flush()
    write(W / (c + ".fine"), dict(rows=rows, new=sorted(new)))
    write(W / (c + ".tiles"), s.DEM)


OUT = "docs/snowrecon_honshu_belt_sweep.json"
SOURCES = "scripts/snowrecon_honshu_belt_sweep_sources.json"
PACKET = OUT[:-5] + "_packet.csv"
ORIGIN = "B71-belt-sweep"
LOT = [
    "role",
    "area",
    "resort",
    "park",
    "land",
    "a13_m2",
    "a13_depth",
    "gis_m2",
    "gis_depth",
    "contract",
    "protected",
    "buildings",
    "residential_m2",
]


@lru_cache(1)
def prior():
    lots = set()
    assemblies = {}
    for name in ["snowbelt", "corridors_a", "corridors_b", "mojgaps"]:
        for row in read("docs/snowrecon_honshu_" + name + ".json")["rows"]:
            code = row["code"]
            if code not in arcs:
                continue
            lots.update(s.ledger.identity(code, p) for p in row["parcels"])
            key = s.ledger.fingerprint(code, row["parcels"])
            assemblies[key] = row
    return lots, assemblies


def history(old):
    # Replay the old method independently, including its fallback grid. Never
    # feed the old terrain, the old role assignment or its tier into #439.
    from unittest.mock import patch

    code = old["code"]
    parcels = old["parcels"]
    geom = b.union(parcels)
    names = [a.NAME(k) for z in (15, 17) for k in s.keys(geom, z)]
    for n in names:
        require(s.sha(P / n) == pins[n]["sha256"])
    with patch.object(b, "CACHE", P), patch.object(b, "OFFLINE_PINS", set(names)):
        ratio = b.surface(geom, 17)[2]
        result = b.measure(code, parcels, old["land"], ratio, False)
    require(result["first_stop"] == old["first_stop"] and ratio == old["coverage1"])
    return dict(first_stop=result["first_stop"], dem=result["dem"], coverage1=ratio)


def coarse_stop(span):
    # #480 observed up to 4.037578556077136 m of relief error. Preserve
    # the full five-metre review band without conferring a terrain tier.
    return "unresolved_near_miss" if 140 <= span < 145 else "relief_prescreen"


def classify_band(t):
    # Also supports the frozen #499 measurement cache, after private tile cleanup.
    for root in t["roots"]:
        if root[2] in ("relief_prescreen", "unresolved_near_miss"):
            root[2] = coarse_stop(root[1])
    for _, _, r in t["assemblies"]:
        if r["first_stop"] in ("relief_prescreen", "unresolved_near_miss"):
            r["first_stop"] = coarse_stop(r["span_m"])
    t["funnel"] = summary(t)


def reclassify():
    data = read(OUT)
    for t in data["towns"]:
        classify_band(t)
    data.pop("_inputs")
    check(data, read(SOURCES))
    write(Path(OUT), s.inputs.stamped(OUT, data))


def summary(town):
    intersecting = set(town["intersecting"])
    cells = town["cells"]
    roots = town["roots"]
    groups = town["assemblies"]
    qualified = [r for r in cells.values() if r["stop"] == "qualified"]
    return dict(
        cells=Counter(r["stop"] for r in cells.values()),
        qualified=len(qualified),
        before=sum(r["searched_before"] for r in qualified),
        now=sum(r["searched_now"] for r in qualified),
        root_filter=Counter(
            "under_size" if r[2] < 1000 else r[1] for r in town["lots"] if r[0] in intersecting
        ),
        deferred_cells=sum(bool(r["deferred_roots"]) for r in qualified),
        with_lots=sum(bool(r["lots"]) for r in qualified),
        eligible=len(roots),
        prescreen=Counter(r[2] for r in roots),
        unique=len(groups),
        links=sum(len(r[3]) for r in roots),
        stops=Counter(r[2]["first_stop"] for r in groups),
        tiers=Counter(r[2]["tier"] for r in groups if "tier" in r[2]),
    )


def town(c, rows, polys):
    cells = read(W / (c + ".cells"))
    for r in cells.values():
        r["regional_v2"] = diagnostic(r["snow22"])
    out = dict(
        code=c,
        name=b.borders(c[:2])[0][c],
        cells=cells,
        roots=[],
        lots=[],
        edges=[],
        assemblies=[],
        new_tiles=[],
        intersecting=[],
    )
    if not order(c)[0]:
        return out
    t = Town(c)
    d = read(W / (c + ".growth"))
    results = read(W / (c + ".fine"))
    out["new_tiles"] = results["new"]
    info = {int(i): v for i, v in d["info"].items()}
    ids = out["intersecting"] = sorted(t.hits)
    sizes = sh.area(s.core.to_metres(t.gs[ids], 32654)) if ids else []
    before, old = prior()
    hits = defaultdict(list)
    for i, size in zip(ids, sizes):
        if size < 1000:
            info.setdefault(i, dict(role="under_size", area=float(size)))
        for j in t.hits[i]:
            hits[j].append(i)
    for j, k in enumerate(t.cells):
        cells[k].update(
            deferred_roots=[],
            searched_before=any(s.ledger.identity(c, t.labels[i]) in before for i in hits[j]),
            searched_now=True,
            lots=len(hits[j]),
        )
    for i, r in sorted(info.items()):
        record = [i] + [r.get(n) for n in LOT]
        while record[-1] is None:
            record.pop()
        out["lots"].append(record)
    for i, edges in d["edges"].items():
        out["edges"].extend(
            [int(i), int(j), v] for j, v in edges.items() if int(i) < int(j) or j not in d["edges"]
        )
    for i, r in sorted(d["eligible"].items(), key=lambda item: item[1]["order"]):
        links = d["attempts"].get(i, [[]])[0]
        if any(results["rows"][n]["first_stop"] == "deferred_budget" for n in links):
            for j in t.hits[int(i)]:
                cells[list(t.cells)[j]]["deferred_roots"].append(int(i))
        out["roots"].append(
            [int(i), r["span_m"], r["stop"], *d["attempts"].get(i, [[], [], []]), r["provisional"]]
        )
    if len(results["rows"]) != len(d["groups"]):
        raise ValueError(c)
    for ids, r in zip(d["groups"], results["rows"]):
        parcels = [
            dict(
                所在=t.labels[i]["所在"],
                地番=t.labels[i]["地番"],
                through=info[i]["role"] == "ski_through",
            )
            for i in ids
        ]
        key = s.ledger.fingerprint(c, parcels)
        if key in old:
            r["historical"] = history(old[key])
        out["assemblies"].append([key, ids, r])
        if r.get("tier"):
            row = s.ledger.record(c, parcels, ORIGIN)
            row.update(
                r,
                verified=False,
                pref_forest="verify via registry",
                resort_ownership="unknown",
                assessed_value="unknown",
            )
            rows.append(row)
            polys[key] = sh.union_all(t.gs[ids])
    return out


def prep(c):
    # Cache the expensive polygon and land tests independently of the building index.
    t = s.Town(c)
    ids = sorted(t.hits)
    areas = sh.area(s.core.to_metres(t.gs[ids], 32654)) if ids else []
    for i, size in zip(ids, areas):
        if size >= 1000:
            t.lot(i)
    write(W / (c + ".land"), t.info)
    print(c, len(t.info), Counter(r["role"] for r in t.info.values()), flush=True)


def require(condition):
    if not condition:
        raise ValueError("Snowbelt evidence mismatch")


def source_record():
    result = read(W / "cellpins")

    def pin(path, expected=None):
        h = s.sha(path)
        require(not expected or h == expected)
        result["sources"][path.name] = h

    for n, h in list(result["sources"].items()):
        pin(W / n, h)
    for c in arcs:
        pin(W / (c + ".cells"))
        if order(c)[0]:
            pin(W / (c + ".growth"))
            pin(W / (c + ".fine"))
        n = c + ".lots"
        pin(P / n, s.KNOWN.get(n) or s.sha(W / n))
        for ext in (".extra", ".tiles"):
            if order(c)[0]:
                result["tiles"].update(read(W / (c + ext)))
    for pref in prefs:
        pin(s.K / (pref + ".zip"), s.PRIOR["archives"][pref + ".zip"]["sha256"])
        pin(s.K / (pref + ".gis"))
    for n in ("ski.json", "buildings.json", "invalid.json"):
        pin(W / n)
    pin(s.c.order.CACHE, s.c.order.PIN)
    for n, h in s.SKI.items():
        pin(s.c.CACHE.parent / "honshu-retry" / n, h)
    result["control"] = read(W / "control.extra")
    for n, h in result["control"].items():
        require(s.sha(s.DIRS[-1] / n) == h)
    result["private"] = []
    for path in a.DEM.glob("*.png"):
        result["tiles"].setdefault(path.name, s.sha(path))
    for n, h in result["tiles"].items():
        path = next(d / n for d in (W, a.DEM, *s.DIRS) if (d / n).is_file())
        require(s.sha(path) == h)
        if path.parent == a.DEM:
            result["private"].append(n)
    result["private"].sort()
    return result


def publish():
    control = read(W / "regression.json")
    s.regression([control])
    rows = []
    polys = {}
    towns = []
    for c in sorted(arcs, key=order):
        out = town(c, rows, polys)
        classify_band(out)
        towns.append(out)
        print(c, out["funnel"], flush=True)
    s.select(rows, polys)
    if rows:
        raise ValueError(
            "Review resort affiliations, neighbours, access and site integrations before publication"
        )
    data = dict(
        origin=ORIGIN,
        towns=towns,
        rows=rows,
        control=control,
        invalid_osm=read(W / "invalid.json"),
        columns=dict(
            lots=["index"] + LOT,
            roots=[
                "index",
                "dem5a_span_m",
                "stop",
                "assembly_indexes",
                "beam_counts",
                "ring2_m",
                "partial",
            ],
            edges=["lot", "neighbour", "shared_m"],
            assemblies=["key", "lots", "measurement"],
        ),
    )
    sources = source_record()
    check(data, sources)
    if Path(SOURCES).exists():
        require(read(SOURCES) == sources)
    write(Path(SOURCES), sources)
    Path(PACKET).write_text(s.packet(rows))
    write(Path(OUT), s.inputs.stamped(OUT, data))


def check(data, sources):
    require(
        set(data) == {"origin", "towns", "rows", "control", "invalid_osm", "columns"}
        and data["origin"] == ORIGIN
    )
    require(data["columns"]["lots"] == ["index"] + LOT)
    require(
        all(
            kind in ("building", "residential") and type(ident) is int
            for kind, ident in data["invalid_osm"]
        )
    )
    require(set(sources) == {"sources", "tiles", "control", "private"})
    import re

    for category in ("sources", "tiles", "control"):
        require(all(re.fullmatch("[0-9a-f]{64}", v) for v in sources[category].values()))
    require(set(sources["private"]) <= sources["tiles"].keys())
    require(all(sources["sources"][n] == pins[n]["sha256"] for n in arcs.values()))
    require(Counter(t["code"] for t in data["towns"]) == Counter(arcs.keys()))
    s.regression([data["control"]])
    require(data["control"]["key"] == read(s.EDGE)["card"]["key"])
    require(sum(len(t["roots"]) for t in data["towns"]) == 36020)
    keys = set()
    tiers = set()
    for t in data["towns"]:
        require(
            set(t)
            == {
                "code",
                "name",
                "cells",
                "roots",
                "lots",
                "edges",
                "assemblies",
                "new_tiles",
                "intersecting",
                "funnel",
            }
        )
        require(t["funnel"] == summary(t) and len(t["new_tiles"]) <= 8000)
        require(all(k[0] == 17 and a.NAME(tuple(k)) in sources["private"] for k in t["new_tiles"]))
        require(t["funnel"]["now"] == t["funnel"]["qualified"])
        for r in t["cells"].values():
            require(
                set(r)
                <= set(
                    "snow22 snow12 stop road_m dem5a regional_v2 searched_before searched_now lots deferred_roots".split()
                )
            )
            require(r["regional_v2"] == diagnostic(r["snow22"]))
            if r["stop"] == "qualified":
                require(
                    r["snow22"] >= 161.3
                    and r["road_m"] <= 1000
                    and r["dem5a"]["span_m"] >= 145
                    and r["searched_now"]
                )
        lots = {r[0]: r[1:] for r in t["lots"]}
        require(all(2 <= len(r) <= len(LOT) for r in lots.values()))
        require(set(t["intersecting"]) <= lots.keys())
        require(len(t["intersecting"]) == sum(t["funnel"]["root_filter"].values()))
        require(t["funnel"]["root_filter"].get("base", 0) == len(t["roots"]))
        for i, span, stop, links, beam, ring2, partial in t["roots"]:
            require(lots[i][0] == "base" and lots[i][1] >= 1000 and len(beam) <= 4)
            require(stop in ("grow", "dem_gap") or stop == coarse_stop(span))
            require((stop == "grow") == bool(links) == ((span or 0) >= 145))
            require(all(kept == min(16, total) for total, kept in beam))
            require(all(i in t["assemblies"][n][1] for n in links))
        groups = t["assemblies"]
        require(set(n for r in t["roots"] for n in r[3]) == set(range(len(groups))))
        for key, ids, r in groups:
            require(1 <= len(ids) <= 5 and key not in keys)
            keys.add(key)
            require(
                set(r)
                <= set(
                    (
                        "first_stop span_m reason tiles missing pixels coverage relief_m low cell road_m "
                        "shortfall_m return_m grid_m p25_upper_m median_m p25_m steep_m steep_pct run35_m "
                        "above30_m2 above30_run_m misses return_avoids cat_terrain_only tbar tier warning "
                        "regional_v2 historical connected_m low_on_base base_m2 snow_g02_22_cm snow_g02_12_cm "
                        "snow_g02_22_v1 snow_g02_22_v2 snow_g02_12_v1 snow_g02_12_v2"
                    ).split()
                )
            )
            require(all(lots[i][0] in ("base", "ski_through") for i in ids))
            require(any(lots[i][0] == "base" for i in ids))
            if r["first_stop"] == "deferred_budget":
                require(r["reason"] in ("tiles", "time"))
            if "cell" in r:
                require(r["regional_v2"] == diagnostic(r["snow_g02_22_cm"]))
            if r["first_stop"] == "no_dem1a":
                require("coverage" in r and "tier" not in r)
                cv = r["coverage"]
                require(set(cv) == {"area_m2", "share_pct", "tiles"})
                require(set(cv["share_pct"]) == {"absent", "nodata_pixels", "covered", "fetch_error"})
                require(abs(sum(cv["share_pct"].values()) - 100) < 1e-6)
                for tile, (area, missing) in cv["tiles"].items():
                    require(
                        a.NAME(tuple(map(int, tile.split("/")))) in sources["tiles"]
                        and 0 <= missing <= area
                    )
            if r["first_stop"] in ("relief_prescreen", "unresolved_near_miss"):
                require(r["first_stop"] == coarse_stop(r["span_m"]) and "tier" not in r)
            if r["first_stop"] == "return_bound":
                require(len(r["grid_m"]) == 5 and max(r["grid_m"]) == r["p25_upper_m"] < 135)
            if "historical" in r:
                require(r["historical"]["first_stop"] == prior()[1][key]["first_stop"])
            if r.get("tier"):
                tiers.add(key)
                require(
                    r["first_stop"] == "registry" and r["low_on_base"] and r["snow_g02_22_v2"] == "pass"
                )
                require(
                    s.rules.vertical(r["relief_m"], r["median_m"], r["p25_m"])
                    == (r["tier"], r["misses"])
                )
    require(not data["rows"])
    require(tiers == {r["key"] for r in data["rows"]})
    require(sum(len(t["cells"]) for t in data["towns"]) == 12017)
    require(sum(len(t["assemblies"]) for t in data["towns"]) == 74894)


def public_check():
    d = s.inputs.cached_payload(OUT)
    check(d, read(SOURCES))
    require(Path(PACKET).read_text() == s.packet(d["rows"]))


def run_fine():
    for c in sorted(arcs, key=order):
        if order(c)[0] and not (W / (c + ".fine")).exists():
            print("measure", c, flush=True)
            fine(c)


def cleanup():
    public_check()
    sources = read(SOURCES)
    retained = set()
    for r in read(OUT)["rows"]:
        t = Town(r["code"])
        labels = {s.ledger.identity(r["code"], p) for p in r["parcels"]}
        geom = sh.union_all(
            [t.gs[i] for i, p in enumerate(t.labels) if s.ledger.identity(r["code"], p) in labels]
        )
        retained.update(a.NAME(k) for z in (15, 17) for k in s.keys(geom, z))
    for n in sources["private"]:
        if n in retained:
            continue
        path = a.DEM / n
        require(path.parent == a.DEM and not path.is_symlink() and s.sha(path) == sources["tiles"][n])
        path.unlink()


def coarse(c):
    t = Town(c)
    land = read(W / (c + ".land"))
    roots = [int(i) for i, r in land.items() if r["role"] == "base"]
    ids = set(roots)
    for i in roots:
        ids.update(t.adj(i))
    acquire(k for i in ids for k in s.keys(t.gs[i], 15))
    for i in roots:
        t.prescreen(i)
    write(W / (c + ".coarse"), dict(edges=t.edges, heights=t.heights, tiles=s.DEM))
    print(c, len(roots), len(ids), flush=True)


def precache():
    """Optional batched stages when the regional OSM index is still building."""
    for c in sorted(arcs, key=order):
        if order(c)[0]:
            prep(c)
            coarse(c)


if __name__ == "__main__":
    import argparse

    stages = dict(
        reclassify=reclassify,
        control=control,
        cells=cells,
        layers=layers,
        replay=replay,
        precache=precache,
        grow=grow_all,
        fine=run_fine,
        publish=publish,
        check=public_check,
        cleanup=cleanup,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=stages)
    step = parser.parse_args().step
    if step not in ("control", "check"):
        setup()
    stages[step]()
