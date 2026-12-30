"""Run 127. Replay the coast survey. Keep AMX and audited lots separate.

Requires the pinned Run 125 Git object, Run 122 local layers and the #322
source directory (SNOWRECON_ACCESS_SOURCES, default $SNOWRECON_SCRATCH/sources).
The offline checker has no dependency on downloads or the Run 125 checkout.
"""

import argparse, csv, datetime, io, json, os, shutil, subprocess, urllib.request, urllib.error
from collections import Counter
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
import importlib.util
import shapely as sh
import snowrecon_verified_fringe as base
from snowrecon_verified_fringe import (
    b,
    c,
    core,
    mid,
    view,
    native,
    ring,
    inputs,
    ROOT,
    require,
)

TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr127"))
COAST = dict(zip("寿都町 黒松内町 積丹町".split(), "01392 01393 01405".split()))
BACK = "上砂川町"
TOWNS = {**COAST, BACK: "01425"}
REV = "cfed651971b5f24b4e3811ed553e030e706ce7e2"
PREFIX = "snowrecon_niseko_coast"
CAP = 100 * 1024**2


def space():
    require(shutil.disk_usage("/").free > 3 * 1024**3, "3 GiB floor")
    require(
        sum(p.stat().st_size for p in TMP.rglob("*") if p.is_file()) < 1536 * 1024**2,
        "scratch limit",
    )


def prior(path):
    try:
        return subprocess.check_output(
            ["git", "--no-lazy-fetch", "show", REV + ":" + path],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        # A squash may remove the branch. Both paths use the same byte pins.
        return (ROOT / path).read_bytes()


def evaluator():
    # Load the reviewed whole-lot evaluator only for rebuilds, never for offline checks.
    src = prior("scripts/snowrecon_yubari_ring.py")
    rules = prior("scripts/snowrecon_site_rules_v3.json")
    require(
        ring.digest(src)
        == "67ec4efa98395df6bb2d8989e6b842043f34ad708d39565d5707180bff7a36e3"
        and ring.digest(rules)
        == "ec358f4eba860416e231ff201de7624075e2de4d40233a8e9697965558b21999",
        "evaluator pin",
    )
    path = TMP / "wholelot.py"
    path.write_bytes(src)
    spec = importlib.util.spec_from_file_location("wholelot", path)
    mod = importlib.util.module_from_spec(spec)
    read = b.read
    with patch.object(
        b,
        "read",
        lambda k: (
            json.loads(rules)
            if k == "scripts/snowrecon_site_rules_v3.json"
            else read(k)
        ),
    ):
        spec.loader.exec_module(mod)
    mod.TOWNS = TOWNS
    mod.cells = lambda name: {
        k: v for k, v in mod.original_cells(name).items() if v["version"] == "v1"
    }
    return mod


PINS = {
    inputs.RING115: "d0181d0c820c784189e32fbbcfef7f04da993742ae9c167743e5a34cf0ec454f",
    inputs.SAPPORO_VERIFIED: "32e6b1e9e55f184180c918d2aaa581bdb223e37c7f7cbbec000b71ec13aed6c3",
    inputs.HB035_TOMAMU: "ff33e92488e67a4de4619b043997164a9845bd2c39f839d2799c98d519b7f705",
}


def edge(g, box):
    part = g.difference(box)
    if not part.area:
        return None
    crs = core.local_crs(g)
    outside = core.to_metres(part, crs)
    return [
        outside.area,
        100 * outside.area / core.to_metres(g, crs).area,
        base.width(outside),
    ]


def assess(r):
    vals = mid.hb.terrain(dict(r, return_mode="natural"))
    misses = {k: limit - v for k, (v, limit) in vals.items() if v < limit}
    require(r["steep"] < base.lidar.STEEP_LIMIT, "new sustained path needs replay")
    mode, miss = base.vertical(r)
    require(not mode or miss, "new terrain survivor")
    return dict(
        misses=misses,
        entry=None,
        reason="no sustained steep cells",
        mode=mode,
        miss=miss,
    )


def replay(rows, lots, mod, budget):
    jobs = []
    ready = []
    for r in rows:
        parts = [lots[k] for k in r["lots"]]
        g = sh.union_all(parts)
        crs = core.local_crs(g)
        seam = sh.union_all(
            [a.intersection(z) for i, a in enumerate(parts) for z in parts[:i]]
        )
        if seam.area:
            local = core.to_metres(seam, crs)
            r["seam"] = [
                local.area,
                100 * local.area / core.to_metres(g, crs).area,
                mod.width(local),
            ]
        r["keys"] = view.keys(g)
        budget.acquire(r["keys"])
        missing = sorted(set(r["keys"]) - budget.verified.keys())
        if missing:
            r.update(gate="dem1a_pending", missing=missing, status="dem1a_pending")
            continue
        jobs.append(
            (g, g, {k: (str(budget.paths[k]), budget.verified[k]) for k in r["keys"]})
        )
        ready.append(r)
    # Workers cannot make network requests. The parent guard also denies spawning,
    # so run these small AMX replays in process.
    for r, job in zip(ready, jobs):
        result = base.measure(job)
        require(
            result.get("gate") == "return", "new terrain survivor requires route check"
        )
        if "median" in r:
            require(
                all(
                    r[k] == result[k]
                    for k in ("median", "p25", "steep", "dem1a_sha256")
                ),
                "native drift",
            )
        r.update(result)
        r["terrain"] = assess(r)
        r["shortfalls"] = mod.shortfalls(r)
        r["status"] = (
            "sliver_review" if r.get("seam") and r["seam"][2] <= 5 else mod.status(r)
        )

        return_status(r)


def return_status(row):
    """The terrain stop controls the tier. Keep independent road gaps as context."""
    row["shortfalls"].update(median=150 - row["median"], p25=135 - row["p25"])
    if (
        row["status"] == "near_miss"
        and max(row["shortfalls"][k] for k in ("median", "p25")) > 10
    ):
        row["status"] = "fail"


def area_screen(raw, eligible, graph, records, previous, review_graph, box):
    """Exhaust connected sets, measuring each union once to avoid double-counting seams."""
    for k, g in raw.items():
        rec = records[k]
        reasons = list(rec["blocks"] + rec["review"])
        if k in previous:
            reasons.append("prior_footprint")
        rec.update(
            original_eligible=k in eligible,
            reasons=[] if k in eligible else reasons,
            edge=edge(g, box),
        )
        require(k in eligible or reasons, "unexplained exclusion")

    def census(edges):
        level = [(k,) for k in sorted(edges)]
        result = {}
        for n in range(1, 6):
            best = None
            for keys in level:
                geom = sh.union_all([raw[k] for k in keys])
                area = core.to_metres(geom, core.local_crs(geom)).area
                if best is None or area > best["area_m2"]:
                    best = dict(
                        lots=list(keys), area_m2=area, shortfall_m2=30000 - area
                    )
            result[str(n)] = dict(count=len(level), maximum=best)
            if n < 5:
                level = ring.grow(level, edges)
        return result

    return dict(
        original=census(graph),
        with_reviews=census(review_graph),
        reasons=dict(
            Counter(
                "+".join(sorted(r["reasons"]))
                for r in records.values()
                if not r["original_eligible"]
            )
        ),
    )


def expand(seeds, raw, env, records, mod, box, budget):
    # Two adjacency steps from a triple, three from a pair. Retain blocked
    # neighbours for disclosure but never include them in growth.
    parts = {k: (g, {}, None) for k, g in raw.items()}
    graph = mod.fu.graph(raw, raw, env[0][-1])
    keys = set(k for r in seeds for k in r["lots"])
    for _ in range(5 - min(len(r["lots"]) for r in seeds)):
        keys.update(set().union(*(graph[k] for k in keys)))
    for k in sorted(keys):
        if k not in records:
            records[k] = dict(mod.describe(raw[k], env), edge=edge(raw[k], box))
        rec = records[k]
        if not rec["blocks"]:
            rec["near"] = ring.distance(raw[k], (env[3],))
    keys = {
        k for k in keys if not records[k]["blocks"] and records[k]["near"] is not None
    }
    require(all(k in keys for r in seeds for k in r["lots"]), "seed eligibility")
    t = dict(
        rows=[dict(r, relief=r["coarse_m"]) for r in seeds],
        edges={k: sorted(graph[k] & keys) for k in keys},
        records=records,
    )
    cache = mod.Terrain(TMP)
    with patch.object(
        base, "order", lambda t, r: (len(r["lots"]), r["mesh"], r["lots"])
    ):
        mod.grow(t, parts, cache)
    growth = t["rows"][len(seeds) :]
    replay([r for r in growth if r["gate"] == "native"], raw, mod, budget)
    for x in growth:
        x.update(
            basis="pending_moj",
            edge=[k for k in x["lots"] if records[k]["edge"]],
            shortfalls=mod.shortfalls(x),
        )
        x.setdefault("status", mod.status(x))
        if x["gate"] == "return":
            return_status(x)
    return growth, cache.pins


def coast(d, src, mod, env, budget):
    import pmtiles.reader as pm
    from threading import Lock

    lock = Lock()
    used = 127

    def read(a, n):
        nonlocal used
        with lock:
            used += n
            require(used <= CAP, "AMX limit")
        return raw(a, n)

    raw = ring.read
    stops = b.read(inputs.SAPPORO_VERIFIED)["stops"]
    excluded = {tuple(sorted(x["lots"])) for x in stops}
    d["excluded"] = [x for x in stops if x["town"] in COAST]
    with (
        patch.object(ring, "TOWNS", list(COAST)),
        patch.object(ring, "read", read),
        patch.object(
            pm, "deserialize_directory", lru_cache(128)(pm.deserialize_directory)
        ),
    ):
        bounds = ring.boundaries()
        archive = ring.Archive(TMP)
        for name in COAST:
            old = src["towns"][name]
            rows = [
                r.copy()
                for r in src["rows"]
                if r["town"] == name and tuple(sorted(r["lots"])) not in excluded
            ]
            box = sh.union_all([b.cell(x["mesh"]) for x in old["cells"]])
            lots = {
                k: sh.geometry.shape(src["shapes"][k]) for x in rows for k in x["lots"]
            }
            records = {}
            for k, g in lots.items():
                records[k] = dict(
                    mod.describe(g, env),
                    edge=edge(g, box),
                    nearest=ring.distance(g, (env[3],)),
                )
            for r in rows:
                r.update(
                    near=r["near_m"]
                    if r["near_m"] is not None
                    else min(
                        (
                            records[k]["nearest"]
                            for k in r["lots"]
                            if records[k]["nearest"] is not None
                        ),
                        default=None,
                    ),
                    relief=r["coarse_m"],
                    review=[k for k in r["lots"] if records[k]["review"]],
                    edge=[k for k in r["lots"] if records[k]["edge"]],
                )
                r["shortfalls"] = mod.shortfalls(r)
                r["status"] = mod.status(r)
                r["basis"] = "pending_moj"
                if "median" in r:
                    r["terrain"] = assess(r)
                    r["needs"] = ["moj2026_audit"] + (
                        ["verify-doyu"] if r["lane"] == "verify-doyu" else []
                    )
                    d["manifest"].update({k: src["manifest"][k] for k in r["keys"]})
            full = [r for r in rows if r["gate"] in ("geometry", "return", "road")]
            for x in full:
                x["prior_gate"] = x["gate"]
            replay(full, lots, mod, budget)
            seeds = [
                x
                for x in full
                if x["status"] == "sliver_review"
                or len(x["terrain"]["misses"]) == 1
                and max(x["terrain"]["misses"].values()) <= 10
            ]
            growth = []
            coarse = {}
            if full or not rows:
                rawlots, partial, cover = ring.parcels(
                    archive, old["cells"], bounds[name]
                )
                require(
                    partial == old["partial"] == 0 and lots.keys() <= rawlots.keys(),
                    "AMX coverage",
                )
                if not rows:
                    prior = ring.excluded()
                    eligible, graph = ring.inventory(rawlots, *env[:2], prior)
                    require(
                        len(eligible) == old["eligible"]
                        and len(rawlots) == old["whole"],
                        "inventory drift",
                    )
                    records = {k: mod.describe(g, env) for k, g in rawlots.items()}
                    previous = [k for k, g in rawlots.items() if ring.overlap(g, prior)]
                    review_graph = mod.fu.graph(
                        [
                            k
                            for k, r in records.items()
                            if not r["blocks"] and k not in previous
                        ],
                        rawlots,
                        env[0][-1],
                    )
                    screen = area_screen(
                        rawlots, eligible, graph, records, previous, review_graph, box
                    )
                if seeds:
                    growth, coarse = expand(
                        seeds, rawlots, env, records, mod, box, budget
                    )
            allrows = rows + growth
            picks = sorted(
                allrows,
                key=lambda x: (
                    "median" not in x,
                    mod.closest(
                        dict(
                            x, near=x["near"] if x["near"] is not None else float("inf")
                        )
                    ),
                ),
            )[:5]
            show = [r for r in allrows if r in picks or "median" in r or "growth" in r]
            if show:
                with patch.object(base, "describe", mod.describe):
                    d["adjacent"].update(
                        base.neighbours(
                            show,
                            [(g, {}, None) for g in rawlots.values()],
                            env,
                            d["shapes"],
                        )
                    )
                for r in show:
                    g = sh.union_all([rawlots[k] for k in r["lots"]])
                    r.update(
                        id=c.digest(g)[:12],
                        town=name,
                        needs=["moj2026_audit"]
                        + (["verify-doyu"] if name != "積丹町" else []),
                    )
            print(name, len(rows), len(full), len(seeds), len(growth), flush=True)
            d["towns"][name] = dict(
                cells=old["cells"],
                whole=old["whole"],
                eligible=old["eligible"],
                records=records,
                rows=allrows,
                closest=[r["lots"] for r in picks],
                census=old["counts"],
                review_seeds=len(seeds),
                growth=len(growth),
                coarse=coarse,
            )
            if not rows:
                d["towns"][name]["area_screen"] = screen
        require(
            all(src["amx"][k] == val for k, val in archive.pins.items()),
            "AMX tile drift",
        )
        d.update(amx=archive.pins, ranges=archive.ranges, amx_bytes=used)


def start(limit):
    TMP.mkdir(exist_ok=True)
    base.TMP = TMP
    base.space = space
    space()
    mod = evaluator()
    src = b.read(inputs.RING115)
    require(all(view.digest(ROOT / k) == v for k, v in PINS.items()), "input pin")
    budget = mid.Budget(TMP, limit)
    with (
        patch.object(base, "TOWNS", TOWNS),
        patch.object(native, "allowed", ring.allowed),
        native.guarded(),
        patch.object(view, "space", space),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
    ):
        pins = {k: v for k, v in base.verify().items() if k in TOWNS.values()}
        header = ring.digest(ring.read(0, 127))
        require(header == src["ranges"]["0:127"], "AMX header")
        budget.controls = set(src["controls"])
        budget.acquire(budget.controls)
        require(
            all(budget.verified.get(k) == src["manifest"][k] for k in budget.controls),
            "GSI control",
        )
        d = dict(
            archives=pins,
            towns={},
            rules=mod.RULES,
            manifest=dict(budget.verified),
            controls=src["controls"],
            sites=[],
            adjacent={},
            shapes={},
            pins=PINS,
            evaluator=REV,
        )
        env = base.layers()
        coast(d, src, mod, env, budget)
        d["manifest"].update(budget.manifest)

    return mod, d, budget, env


def probe():
    url = "https://www.geospatial.jp/ckan/api/3/action/status_show"
    try:
        with urllib.request.urlopen(url, timeout=25) as resp:
            code = resp.status
    except urllib.error.HTTPError as e:
        code = e.code
    except OSError:
        code = None
    return dict(
        url=url,
        status=code,
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )


def download(pins):
    sources = {Path(x["url"]).name: x for x in b.read("scripts/snowrecon_moj2026.json")}
    for code in COAST.values():
        space()
        pin = pins[code]
        src = sources[pin["filename"]]
        dest = TMP / pin["filename"]
        try:
            with urllib.request.urlopen(src["url"], timeout=90) as r:
                raw = r.read(src["bytes"] + 1)
        except OSError:
            pin.update(match=False, actual=None)
            continue
        actual = ring.digest(raw)
        pin.update(match=actual == pin["sha256"], actual=actual)
        if pin["match"]:
            dest.write_bytes(raw)


def existing():
    ids = set()

    def visit(o):
        if isinstance(o, list):
            for x in o:
                visit(x)
        if isinstance(o, dict):
            if o.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in o:
                ids.add(c.digest(sh.geometry.shape(o)))
            else:
                for x in o.values():
                    visit(x)

    for path in (
        *ring.EXCLUDE,
        inputs.SAPPORO_VERIFIED,
        inputs.HB035_TOMAMU,
        inputs.DISCRETION_SWEEP,
        inputs.VERIFIED_FRINGE,
        inputs.FURANO_VERIFIED,
        inputs.SWEETGRASS_NISEKO,
        inputs.LIFT_GROWTH,
        inputs.LOT_MIN,
        inputs.SKITHROUGH_PREVIEW,
    ):
        visit(b.read(path))
    cards = prior("docs/snowrecon_yubari_ring_cards.json")
    require(
        ring.digest(cards)
        == "abaddc4d35181f640d2a3d97930e71fb13c35f3ec9da8e380f1e169ec17eff53",
        "Run 125 cards",
    )
    visit(json.loads(cards))
    return ids


def verified(name, d, mod, budget, env, seen):
    pin = d["archives"][TOWNS[name]]
    base.stage(pin)
    cache = mod.Terrain(TMP)
    rays = mod.Terrain(TMP)
    with (
        native.guarded(),
        patch.object(view, "space", space),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
        patch.object(base, "TOWNS", TOWNS),
    ):
        items = mod.inventory(name, pin, env)
        t = mod.coarse(name, items, env, cache)
        mod.grow(t, items[0], cache)
        mod.native_screen(name, t, budget, pin)
        floor = b.floor
        original = mod.decide

        def regional(town, p, **opts):
            if name != BACK:
                opts["region"] = "Shiribeshi"
                if opts["version"] != "v1":
                    return "fail"
            return floor(town, p, **opts)

        def decide(row, *args):
            with patch.object(b, "floor", regional):
                gate = original(row, *args)
            if name == "積丹町" and "verify-doyu" in row.get("needs", []):
                row["needs"].remove("verify-doyu")
            return gate

        # Run 125's destination argument is called furano. Supply the Niseko lift instead.
        state = dict(
            d, furano=b.read(inputs.VIEW_FIRST)["lifts"]["niseko"], targets=d["targets"]
        )
        with patch.object(mod, "decide", decide):
            mod.finish(name, pin, t, env, budget, state, seen, rays)
        box = sh.union_all([b.cell(k) for k in t["cells"]])
        for k, record in t["records"].items():
            record["edge"] = edge(items[0][k][0], box)
        for r in t["rows"]:
            r["edge"] = [k for k in r["lots"] if t["records"][k]["edge"]]
            if r["gate"] == "dem1a_pending":
                r["status"] = "dem1a_pending"
            if r["gate"] == "eligible":
                seen.add(c.digest(sh.geometry.shape(r["geometry"])))
        t.update(coarse=cache.pins, rays=rays.pins)
        return t


def groups(d):
    yield from d["towns"].items()
    if "kamisunagawa" in d:
        yield BACK, d["kamisunagawa"]
    yield from d["phase_b"].items()


def cards(d):
    for name, t in groups(d):
        for r in t["rows"]:
            if (
                r["lots"] in t["closest"]
                or "median" in r
                and name in COAST
                and r.get("basis") == "pending_moj"
                or r.get("audit")
            ):
                yield name, t, r


def access(d, mod):
    import snowrecon_access as a

    folder = Path(os.getenv("SNOWRECON_ACCESS_SOURCES", TMP / "sources"))
    a.sources(folder)
    shapes = {
        r["id"]: sh.geometry.mapping(
            sh.union_all([sh.geometry.shape(d["shapes"][k]) for k in r["lots"]])
        )
        for _, _, r in cards(d)
    }
    table = a.build(
        folder, [("niseko-coast", [[key, None, None, g] for key, g in shapes.items()])]
    )
    d["access"] = table
    for key, g in shapes.items():
        d["travel"][key] = mod.getting_there(sh.geometry.shape(g), table, key)


def csv_text(rows):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def files(d):
    rows = [
        [
            "town",
            "lots",
            "gate",
            "status",
            "area_m2",
            "coarse_m",
            "relief_1a",
            "median",
            "p25",
            "steep",
            "nearest_road_m",
            "station_road_m",
            "review",
            "edge",
            "shortfalls_m",
            "missing_tiles",
            "prior_gate",
            "seam_m2_pct_width_m",
            "edge_m2_pct_width_m",
            "review_m2_pct_width_m",
        ]
    ]
    for name, t in groups(d):
        for r in t["rows"]:
            rows.append(
                [
                    name,
                    "+".join(r["lots"]),
                    r["gate"],
                    r["status"],
                    r["ha"] * 10000 if "ha" in r else r["area"],
                    r.get("relief"),
                    *(
                        r.get(k)
                        for k in (
                            "relief_1a",
                            "median",
                            "p25",
                            "steep",
                            "near",
                            "road_m",
                        )
                    ),
                    "+".join(r["review"]),
                    "+".join(r["edge"]),
                    json.dumps(r["shortfalls"], sort_keys=True),
                    "+".join(r.get("missing", [])),
                    r.get("prior_gate"),
                    json.dumps(r.get("seam")),
                    json.dumps([t["records"][k]["edge"] for k in r["edge"]]),
                    json.dumps(
                        [t["records"][k]["overlaps"] for k in r["review"]],
                        sort_keys=True,
                    ),
                ]
            )
    yield "_ledger", csv_text(rows)
    yield (
        "_pending_moj",
        csv_text(
            [["town", "fingerprint", "lots", "needs"]]
            + [
                [r["town"], r["id"], "+".join(r["lots"]), "+".join(r["needs"])]
                for r in d["queue"]["finds"]
            ]
        ),
    )
    if d["phase_b"]:
        packet = [["town", "fingerprint", "count", "所在", "地番", "needs"]]
        for r in d["sites"]:
            if (
                r["town"] in d["phase_b"]
                and r["gate"] == "eligible"
                and not r["miss"]
                and r["audit"]
                and not r["review"]
            ):
                for ref in r["refs"]:
                    packet.append(
                        [
                            r["town"],
                            r["id"],
                            len(r["lots"]),
                            ref["所在"],
                            ref["地番"],
                            "+".join(r["needs"]),
                        ]
                    )
        yield "", csv_text(packet)


def publish(d):
    d["seam_reviews"] = {
        r["id"]: r["seam"]
        for t in d["towns"].values()
        for r in t["rows"]
        if r.get("seam")
    }
    d["queue"]["reason"] = (
        "No coastal assembly cleared the return screen"
        if not d["queue"]["finds"]
        else "Parcel audit pending"
    )
    d["queue"]["command"] = (
        "python3 scripts/snowrecon_niseko_coast.py --phase B --max-new-tiles 5000"
    )
    d["queue"]["key_scope"] = (
        "Exact replay windows for measured AMX sets. New archive footprints determine additional keys."
    )

    for name, t in groups(d):
        t["totals"] = {
            str(i): dict(Counter(r["gate"] for r in t["rows"] if len(r["lots"]) == i))
            for i in range(1, 6)
        }
        if name == BACK or name in d["phase_b"] and t is d["phase_b"][name]:
            t["census"] = {
                str(i): dict(
                    Counter(r["status"] for r in t["rows"] if len(r["lots"]) == i)
                )
                for i in range(1, 6)
            }
    for suffix, content in files(d):
        (ROOT / "data" / (PREFIX + suffix + ".csv")).write_text(content)
    (ROOT / inputs.NISEKO_COAST).write_text(
        json.dumps(
            inputs.stamped(inputs.NISEKO_COAST, d),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )


def upgrades(finds, pin):
    parts = list(base.restore(pin))
    tree = sh.STRtree([v[0] for v in parts])
    out = []
    for r in finds:
        matches = []
        for shape in r["parcels"]:
            g = sh.geometry.shape(shape)
            matches.append(
                max(
                    ((base.agreement(g, parts[i][0]), int(i)) for i in tree.query(g)),
                    default=(0, None),
                )
            )
        ok = all(v >= 0.95 for v, i in matches) and len(
            set(i for v, i in matches)
        ) == len(matches)
        refs = mid.audit([parts[i] for _, i in matches]) if ok else []
        out.append(
            dict(
                id=r["id"],
                agreement=[v for v, _ in matches],
                audit=bool(refs),
                refs=refs,
                needs=[k for k in r["needs"] if not refs or k != "moj2026_audit"],
            )
        )
    return out


def finish(mod, d, budget, env, phase):
    seen = existing()
    d.update(
        phase="A",
        phase_b={},
        travel={},
        targets={
            k: v
            for k, v in base.targets_for_rays().items()
            if k in ("niseko", "yotei", "rusutsu")
        },
        existing=len(seen),
    )
    d["queue"] = dict(
        archives={k: d["archives"][k] for k in COAST.values()},
        cells={n: base.cells(n) for n in COAST},
        finds=[],
        keys=sorted(
            {
                k
                for t in d["towns"].values()
                for r in t["rows"]
                for k in r.get("keys", [])
            }
        ),
    )
    d["ckan"] = probe() if phase != "A" else None
    if d["ckan"] and d["ckan"]["status"] == 200:
        download(d["archives"])
        with (
            patch.object(base, "CACHE", TMP),
            patch.dict(os.environ, SNOWRECON_MOJ_CACHE=str(TMP)),
        ):
            for name, code in COAST.items():
                pin = d["archives"][code]
                if pin["match"]:
                    t = verified(name, d, mod, budget, env, seen)
                    t["upgrades"] = upgrades(
                        [r for r in d["queue"]["finds"] if r["town"] == name], pin
                    )
                    d["phase_b"][name] = t
        if d["phase_b"]:
            d["phase"] = "A+B"
    if not d["queue"]["finds"]:
        d["kamisunagawa"] = verified(BACK, d, mod, budget, env, seen)
    d["sites"].sort(key=mod.rank)
    d["manifest"].update(budget.manifest)
    d["downloaded"] = sorted(budget.downloaded)
    d["slivers"] = {
        k: v["overlaps"]
        for t in [x for _, x in groups(d)] + [dict(records=d["adjacent"])]
        for k, v in t["records"].items()
        if v["review"]
    }
    with native.guarded():
        access(d, mod)
    space()
    print(
        d["phase"],
        d["ckan"],
        len(d["sites"]),
        "sites",
        len(d["downloaded"]),
        "new requests",
        d["amx_bytes"],
        "AMX bytes",
        flush=True,
    )

    publish(d)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--towns", default=",".join(COAST), choices=[",".join(COAST)])
    parser.add_argument("--phase", choices=["auto", "A", "B"], default="auto")
    parser.add_argument("--max-new-tiles", type=int, default=5000)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 5000, "DEM1A limit")
    finish(*start(args.max_new_tiles), args.phase)
