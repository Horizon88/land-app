"""Run 129. Parcel-first Hokkaido fringe survey. AMX never establishes title."""

import argparse
import json
import os
import shutil
import zipfile
from collections import Counter
from functools import lru_cache
from pathlib import Path
from threading import Lock
from unittest.mock import patch

import shapely as sh
import snowrecon_niseko_coast as coast
import snowrecon_yubari_ring as whole
from snowrecon_niseko_coast import (
    ROOT,
    b,
    base,
    c,
    core,
    inputs,
    mid,
    native,
    require,
    ring,
    view,
)

TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr129"))
TOWNS = ("三笠市", "恵庭市", "千歳市")
PREFIX = "snowrecon_furano_rusutsu_fringe"
CAP = 120 * 1024**2


def space():
    require(shutil.disk_usage("/").free > 3 * 1024**3, "disk floor")
    require(
        sum(p.stat().st_size for p in TMP.rglob("*") if p.is_file()) < 1536 * 1024**2,
        "scratch cap",
    )


def codes():
    return {
        p["N03_004"]: p["N03_007"]
        for f in b.scan.boundaries()
        for p in [f["properties"]]
        if p["N03_004"] in TOWNS
    }


def cells(name):
    return {k: v["margin"] for k, v in base.cells(name).items() if v["version"] == "v1"}


def amx(d, cap):
    import pmtiles.reader as pm

    raw = ring.read
    lock = Lock()
    d["bytes"] = 0

    def read(a, n):
        with lock:
            d["bytes"] += n
            require(d["bytes"] <= CAP, "AMX cap")
        return raw(a, n)

    with (
        patch.object(ring, "TOWNS", TOWNS),
        patch.object(ring, "read", read),
        patch.object(
            pm, "deserialize_directory", lru_cache(128)(pm.deserialize_directory)
        ),
    ):
        bounds = ring.boundaries()
        archive = ring.Archive(TMP)
        require(
            archive.ranges["0:127"] == b.read(inputs.RING115)["ranges"]["0:127"],
            "AMX header",
        )
        require(base.preflight(cap), "DEM1A preflight")
        d["controls"] = sorted(cap.controls)
        result = {}
        for n in TOWNS:
            meshes = cells(n)
            rows = [dict(mesh=k, amx=ring.tiles(b.cell(k), 16)) for k in meshes]
            lots, partial, seen = ring.parcels(archive, rows, bounds[n])
            idx = sh.STRtree(list(lots.values()))
            gaps = [
                k
                for k in meshes
                if not len(idx.query(b.cell(k), predicate="intersects"))
            ]
            d["towns"][n] = dict(
                cells=meshes, amx_gap=gaps, partial=partial, tiles=seen
            )
            print(n, len(meshes), len(gaps), len(lots), partial, d["bytes"], flush=True)
            # Follow the complete exterior of every intersecting lot for the
            # neighbour audit. This halo never adds a new qualifying snow cell.
            halo = {}
            if lots:
                area = sh.union_all([g.envelope.buffer(0.0006) for g in lots.values()])
                tiles = sorted(
                    {
                        k
                        for g in lots.values()
                        for k in ring.tiles(g.envelope.buffer(0.0006), 16)
                    }
                )
                with patch.object(b, "cell", lambda _: area):
                    around, missing, cover = ring.parcels(
                        archive, [dict(mesh=None, amx=tiles)], bounds[n]
                    )
                require(not missing and not partial, "incomplete AMX fragments")
                halo = {k: g for k, g in around.items() if k not in lots}
                d["towns"][n]["halo_tiles"] = cover
            result[n] = (lots, halo)
        d.update(ranges=archive.ranges, amx=archive.pins)
        return result


def measure_lots(name, lots, env):
    zones = cells(name)
    keys = sorted(zones)
    meshes = [b.cell(k) for k in keys]
    idx = sh.STRtree(meshes)
    box = sh.union_all(meshes)
    sh.prepare(box)
    out = {}
    for k, g in lots.items():
        matches = sorted(keys[i] for i in idx.query(g, predicate="intersects"))
        rec = whole.describe(g, env)
        rec.update(cells=matches, edge=None if box.covers(g) else coast.edge(g, box))
        out[k] = rec
    return out


def coarse(name, lots, records, env, cache):
    keys = [k for k, v in records.items() if not v["blocks"]]
    graph = whole.fu.graph(keys, lots, env[0][-1])
    print(name, len(records), len(keys), "clear or review", flush=True)
    parts = {k: (g, {}, None) for k, g in lots.items()}
    zones = cells(name)
    lift = b.read(inputs.VIEW_FIRST)["lifts"][
        "furano" if name == TOWNS[0] else "rusutsu"
    ]["point"]
    crs = core.local_crs(next(iter(lots.values())))
    roads = env[3]
    extent = sh.box(*sh.total_bounds(list(lots.values()))).buffer(0.06)
    tree = sh.STRtree(core.to_metres(roads.geometries.take(roads.query(extent)), crs))
    for k in keys:
        g = core.to_metres(lots[k], crs)
        records[k]["near"] = g.distance(tree.geometries[tree.nearest(g)])
    t = dict(records=records, edges={k: sorted(v) for k, v in graph.items()}, rows=[])
    for group in whole.candidates(records, graph):
        t["rows"].append(whole.evaluate_coarse(t, group, parts, cache))
    print(name, Counter(x["gate"] for x in t["rows"]), flush=True)
    with patch.object(base, "order", lambda t, r: (len(r["lots"]), r["lots"])):
        whole.grow(t, parts, cache)
    for r in t["rows"]:
        p = sh.union_all([lots[k] for k in r["lots"]]).centroid
        r.update(
            km=core.hav_km((p.y, p.x), lift[::-1]),
            margin=max(zones[i] for k in r["lots"] for i in records[k]["cells"]),
        )
    t["rows"].sort(key=lambda r: (len(r["lots"]), r["km"], -r["margin"], r["lots"]))
    return t


def shortlist(t, lots, cache):
    # Include every thin-overlap assembly in the role search, even below
    # the usual coarse threshold. Deduplicate shared growth configurations.
    seen = {tuple(r["lots"]) for r in t["rows"]}
    parts = {k: (g, {}, None) for k, g in lots.items()}
    reviews = [r for r in t["rows"] if r["review"] and len(r["lots"]) <= 3]
    for seed in reviews:
        trial = dict(t, rows=[seed])
        with patch.object(base, "order", lambda t, r: r["lots"]):
            whole.grow(trial, parts, cache)
        for r in trial["rows"][1:]:
            key = tuple(r["lots"])
            if key not in seen:
                t["rows"].append(r)
                seen.add(key)
    # Use all interior samples on the union, including the lower return lot.
    with patch.object(b.scan, "mosaic", cache.stitch):
        for r in t["rows"]:
            if r["gate"] in ("area", "coarse_road"):
                continue
            g = sh.union_all([lots[k] for k in r["lots"]])
            z, _ = c.coarse(g)
            r.update(
                relief=z,
                gate="void" if z is None else "coarse_relief" if z < 150 else "native",
            )


def neighbours(d, t, lots, halo, env, cache, cap, refs):
    all_lots = {**lots, **halo}
    index = list(all_lots)
    parts = [(all_lots[k], {}, None) for k in index]
    tree = sh.STRtree([v[0] for v in parts])
    box = sh.union_all([b.cell(k) for k in t["cells"]])
    adjacent = {}
    for r in t["rows"]:
        if r["id"] not in d["cards"]:
            continue
        for k in r["lots"]:
            if k in adjacent:
                continue
            links = base.graph_for(lots[k], tree, parts, env[0][-1])
            adjacent[k] = {index[i]: e for i, e in links.items()}
    t["adjacent"] = adjacent
    for k in sorted(
        set(adjacent).union(*(links.keys() for links in adjacent.values()))
    ):
        g = all_lots[k]
        v = t["records"].get(k)
        if not v:
            v = t.setdefault("outside", {})[k] = dict(
                whole.describe(g, env), edge=coast.edge(g, box)
            )
        d["shapes"][k] = sh.geometry.mapping(g)
        if refs:
            v["ref"] = refs[k]
        if v["review"]:
            clips = whole.intersections(g, env)
            v["clips"] = {
                kind: sh.geometry.mapping(clips[kind]) for kind in v["review"]
            }
        profile = v.get("profile") or whole.profile(g, cache)
        if "high" in profile:
            v["relief"] = profile["high"] - profile["low"]
        else:
            keys = view.keys(g)
            cap.acquire(keys)
            v["relief_keys"] = keys
            if set(keys) <= cap.verified.keys():
                with patch.object(base.lidar, "load", cap.load):
                    _, _, ratio, z, _ = base.lidar.surface(g)
                    if ratio == 1:
                        v["relief"] = z
            if "relief" not in v:
                v["relief_reason"] = "no complete elevation sample"


def native_gates(name, r, g, env, cap, cache):
    r["keys"] = view.keys(g)
    cap.acquire(r["keys"])
    missing = sorted(set(r["keys"]) - cap.verified.keys())
    if missing:
        r.update(
            missing=missing,
            gate="no_dem1a_coverage"
            if any(cap.manifest.get(k) == "404" for k in missing)
            else "budget",
        )
        return
    r.update(
        base.measure(
            (g, g, {k: (str(cap.paths[k]), cap.verified[k]) for k in r["keys"]})
        )
    )
    if r["gate"] != "native":
        return
    floor = b.floor

    def region(n, point, **kw):
        kw["region"] = "Kamikawa" if n == TOWNS[0] else "Shiribeshi"
        if kw["region"] != "Kamikawa" and kw["version"] == "v2":
            return "fail"
        return floor(n, point, **kw)

    with (
        patch.object(b, "floor", region),
        patch.object(base.lidar, "load", cap.load),
        patch.object(base.lidar, "prefetch", lambda g: None),
    ):
        r["gate"] = whole.decide(r, g, env, cap)
    if r["gate"] == "eligible":
        from snowrecon_sapporo_verified import sight

        if name == TOWNS[0]:
            targets = {
                k: v
                for k, v in b.read(inputs.YUBARI_RING)["targets"].items()
                if k in ("tokachidake", "furano", "yubari")
            }
        else:
            targets = {
                k: v["point"]
                for k, v in b.read(inputs.VIEW_FIRST)["targets"].items()
                if k in ("yotei", "rusutsu")
            }
            import osmium

            path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
            require(
                view.digest(path)
                == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"],
                "OSM",
            )
            for node in (
                osmium.FileProcessor(str(path))
                .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
                .with_filter(osmium.filter.TagFilter(("natural", "peak")))
            ):
                if node.tags.get("name") in (
                    "恵庭岳",
                    "樽前山",
                    "風不死岳",
                ) and node.tags.get("ele"):
                    targets[node.tags["name"]] = [
                        node.location.lon,
                        node.location.lat,
                        float(node.tags["ele"]),
                    ]
        r["view"] = sight(g, cap, cache, targets)


def audit(keys, lots, refs, source):
    row = dict(
        parcel_count=len(keys),
        parcels=[refs[k] for k in keys],
        parcel_geometries=[sh.geometry.mapping(lots[k]) for k in keys],
    )
    matches, errors = base.audit.match(row, source)
    return not errors and len(matches) == len(keys)


def process(name, t, lots, halo, d, env, cache, cap, refs=None):
    t["basis"] = "MOJ 2026" if refs is not None else "AMX 2024"
    t["lane"] = "verify-doyu" if name in d["listed"] else "base"
    t.update(rows=[], records={}, closest=[], adjacent={}, counts={})
    if not lots:
        return
    records = measure_lots(name, lots, env)
    result = coarse(name, lots, records, env, cache)
    shortlist(result, lots, cache)
    t.update(result)
    lift = b.read(inputs.VIEW_FIRST)["lifts"][
        "furano" if name == TOWNS[0] else "rusutsu"
    ]["point"]
    source = {base.audit.key(v): lots[k] for k, v in (refs or {}).items()}
    for r in t["rows"]:
        ks = r["lots"]
        g = sh.union_all([lots[k] for k in ks])
        p = g.centroid
        r.update(
            id=c.digest(g),
            town=name,
            km=core.hav_km((p.y, p.x), lift[::-1]),
            margin=max(t["cells"][i] for k in ks for i in records[k]["cells"]),
            edge=[k for k in ks if records[k]["edge"]],
        )
    t["rows"].sort(key=lambda r: (len(r["lots"]), r["km"], -r["margin"], r["lots"]))
    for r in t["rows"]:
        if r["gate"] == "native":
            g = sh.union_all([lots[k] for k in r["lots"]])
            native_gates(name, r, g, env, cap, cache)
        r["shortfalls"] = whole.shortfalls(r)
        r["gap_m"] = whole.closest(r)[0] if r.get("relief") is not None else None
        if r["gate"] == "eligible":
            if name not in d["listed"] and "verify-doyu" in r["needs"]:
                r["needs"].remove("verify-doyu")
            if refs is None:
                r["needs"].append("moj2026_audit")
            else:
                r["audit"] = audit(r["lots"], lots, refs, source)
                if not r["audit"]:
                    r["gate"] = "audit_failed"
        r["status"] = whole.status(r) if r["gate"] == "eligible" else r["gate"]
        if r["gate"] == "eligible":
            if refs is None:
                r["status"] = "pending_moj"
            d["sites"].append(r["id"])
    picks = sorted(t["rows"], key=whole.closest)[:5]
    t["closest"] = [x["id"] for x in picks]
    t["counts"] = {
        str(n): dict(Counter(r["gate"] for r in t["rows"] if len(r["lots"]) == n))
        for n in range(1, 6)
    }
    for r in t["rows"]:
        if (
            r in picks
            or r.get("seed")
            or r.get("growth")
            or r.get("keys")
            or r["review"]
            or r["shortfalls"]
        ):
            d["cards"][r["id"]] = r
    neighbours(d, t, lots, halo, env, cache, cap, refs)
    print(
        name,
        t["counts"],
        "best relief",
        max((r.get("relief") or 0 for r in t["rows"]), default=None),
        flush=True,
    )


def access_cards(d):
    import snowrecon_access as access

    source = Path(
        os.environ.get(
            "SNOWRECON_ACCESS_SOURCES", Path.home() / ".cache/snowrecon/story/access"
        )
    )
    access.sources(source)
    shapes = {
        k: sh.union_all([sh.geometry.shape(d["shapes"][p]) for p in x["lots"]])
        for k, x in d["cards"].items()
    }
    table = access.build(
        source,
        [
            (
                "furano-rusutsu-fringe",
                [[k, None, None, sh.geometry.mapping(g)] for k, g in shapes.items()],
            )
        ],
    )
    d["access"] = table
    for k, g in shapes.items():
        d["cards"][k]["travel"] = whole.getting_there(g, table, k)


def verified_archives(catalogue):
    import re
    import urllib.parse

    out = {}
    for n, code in catalogue.items():
        url = (
            "https://www.geospatial.jp/ckan/api/3/action/package_search?"
            + urllib.parse.urlencode(dict(q=n + " 登記所", rows=100))
        )
        with urllib.request.urlopen(url, timeout=45) as f:
            data = json.load(f)
        (candidate,) = {
            v["url"]
            for group in data["result"]["results"]
            for v in group["resources"]
            if v["url"].startswith("https://www.geospatial.jp/ckan/")
            and re.fullmatch(code + r"-\d+-2026\.zip", Path(v["url"]).name)
        }
        dest = TMP / Path(candidate).name
        hashes = []
        for _ in range(2):
            space()
            with (
                urllib.request.urlopen(candidate, timeout=180) as response,
                dest.open("wb") as target,
            ):
                while chunk := response.read(1024**2):
                    target.write(chunk)
                    space()
            require(zipfile.is_zipfile(dest), "MOJ format")
            hashes.append(view.digest(dest))
        require(hashes[0] == hashes[1], "MOJ archive drift")
        out[n] = dict(url=candidate, code=code, sha256=hashes[0], repeat=hashes[1])
    (ROOT / "data/snowrecon_moj2026_r129_pins.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    )
    return out


def phase_b(d, env, cache, cap):
    for n, pin in d["archives"].items():
        area = sh.union_all([b.cell(k) for k in cells(n)])
        sh.prepare(area)
        local = {}
        halo = {}
        refs = {}
        for g, ref in b.whole_lots(whole.fringe.stream(TMP / Path(pin["url"]).name)):
            k = c.digest(g)
            refs[k] = {f: ref[f] for f in ("所在", "地番")}
            (local if area.intersects(g) else halo)[k] = g
        pool = {**local, **halo}
        keys = list(pool)
        tree = sh.STRtree(list(pool.values()))
        source = {base.audit.key(refs[k]): g for k, g in pool.items()}
        for site in d["queue"][n]["finds"]:
            hits = []
            for geom in site["parcels"]:
                g = sh.geometry.shape(geom)
                hits.append(
                    max(
                        (
                            (base.agreement(g, pool[keys[i]]), keys[i])
                            for i in tree.query(g)
                        ),
                        default=(0, None),
                    )
                )
            matched = [k for _, k in hits]
            ok = (
                all(f >= 0.95 for f, _ in hits)
                and len(set(matched)) == len(hits)
                and audit(matched, pool, refs, source)
            )
            site.update(matches=hits, audit=ok)
            if ok:
                site.update(
                    refs=[refs[k] for k in matched],
                    needs=[k for k in site["needs"] if k != "moj2026_audit"],
                )
        t = d["towns"][n] = dict(cells=cells(n))
        process(n, t, local, halo, d, env, cache, cap, refs)


def run(phase, limit):
    TMP.mkdir(exist_ok=True)
    space()
    base.TMP = TMP
    base.space = space
    status = coast.probe()
    if phase == "B":
        require(status["status"] == 200, "CKAN unavailable")
    catalogue = codes()
    listed = [
        m["name"]
        for group in b.read(inputs.DOYU_TABLE)["districts"].values()
        for m in group["municipalities"]
        if m["name"] in TOWNS
    ]
    d = dict(
        ckan=status,
        phase="A",
        codes=catalogue,
        listed=listed,
        rules=whole.RULES,
        towns={},
        sites=[],
        cards={},
        shapes={},
        queue={},
        archives={},
        legacy_revision="4fb88ce13d320f08448aa129fc8a9473fc2d8a95",
    )
    cap = mid.Budget(TMP, limit)
    cache = whole.Terrain(TMP)
    if phase != "A" and status["status"] == 200:
        d["archives"] = verified_archives(catalogue)
    with (
        patch.object(base, "TOWNS", catalogue),
        patch.object(native, "allowed", ring.allowed),
        native.guarded(),
        patch.object(view, "space", space),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
    ):
        data = amx(d, cap)
        env = base.layers()
        for n, (lots, halo) in data.items():
            t = d["towns"][n]
            process(n, t, lots, halo, d, env, cache, cap)
            d["queue"][n] = dict(
                code=catalogue[n],
                cells=list(t["cells"]),
                amx_gap=t["amx_gap"],
                finds=[
                    dict(
                        id=r["id"],
                        keys=r["keys"],
                        needs=r["needs"],
                        parcels=[d["shapes"][k] for k in r["lots"]],
                    )
                    for r in t["rows"]
                    if r["gate"] == "eligible"
                ],
            )
        if d["archives"]:
            d.update(
                phase="B", phase_a=d["towns"], towns={}, sites=[], cards={}, shapes={}
            )
            phase_b(d, env, cache, cap)
        d.update(
            coarse=cache.pins, manifest=cap.manifest, downloaded=sorted(cap.downloaded)
        )
        access_cards(d)
    space()
    return d


def packets(d):
    ledger = [
        [
            "town",
            "kind",
            "fingerprint",
            "lots",
            "count",
            "gate",
            "area_m2",
            "coarse_m",
            "gap_m",
            "road_proximity_m",
            "relief_1a",
            "median",
            "p25",
            "steep",
            "station_road_m",
            "edge_m2_pct_width",
            "overlaps_m2_pct_width",
            "review",
            "missing",
        ]
    ]
    lookup = [["count", "town", "id", "所在", "地番", "needs"]]
    pending = [["count", "town", "id", "lots", "needs", "keys"]]
    for name, t in d["towns"].items():
        for mesh in d["queue"][name]["amx_gap"]:
            ledger.append([name, "cell", mesh, "", 0, "amx_gap"])
        for kind in ("records", "outside"):
            for key, v in sorted(t.get(kind, {}).items()):
                reason = " ".join(v["blocks"]) or (
                    "sliver_review" if v["review"] else "clear"
                )
                ledger.append(
                    [
                        name,
                        kind,
                        key,
                        key,
                        1,
                        reason,
                        v["area"],
                        None,
                        None,
                        v.get("near"),
                        None,
                        None,
                        None,
                        None,
                        None,
                        json.dumps(v["edge"]),
                        json.dumps(v["overlaps"], sort_keys=True),
                        " ".join(v["review"]),
                    ]
                )
        for r in t["rows"]:
            keys = r["lots"]
            ledger.append(
                [
                    name,
                    "assembly",
                    r["id"],
                    " ".join(keys),
                    len(keys),
                    r["gate"],
                    r["area"],
                    r.get("relief"),
                    r["gap_m"],
                    r["near"],
                    r.get("relief_1a"),
                    r.get("median"),
                    r.get("p25"),
                    r.get("steep"),
                    r.get("road_m"),
                    " ".join(r["edge"]),
                    None,
                    " ".join(r["review"]),
                    " ".join(r.get("missing", [])),
                ]
            )
            if r["status"] == "pending_moj":
                pending.append(
                    [
                        len(keys),
                        name,
                        r["id"],
                        " ".join(keys),
                        " ".join(r["needs"]),
                        " ".join(r["keys"]),
                    ]
                )
            if (
                d["phase"] == "B"
                and r.get("audit")
                and r["status"] in ("pass", "conditional")
                and not r["review"]
            ):
                for key in keys:
                    v = t["records"][key]
                    if any(v["overlaps"].get(k, [0])[0] for k in ("kokuyu", "hoan")):
                        raise ValueError("forest overlap")
                    lookup.append(
                        [
                            len(keys),
                            name,
                            r["id"],
                            v["ref"]["所在"],
                            v["ref"]["地番"],
                            " ".join(r["needs"]),
                        ]
                    )
    for line in ledger:
        line.extend([None] * (len(ledger[0]) - len(line)))
    return {
        "_ledger": coast.csv_text(ledger),
        "_pending_moj": coast.csv_text(pending),
        "": coast.csv_text(lookup[:1] + sorted(lookup[1:])),
    }


def publish(d):
    space()
    for suffix, text in packets(d).items():
        (ROOT / f"data/{PREFIX}{suffix}.csv").write_text(text)
    path = inputs.FURANO_RUSUTSU_FRINGE
    (ROOT / path).write_text(
        json.dumps(
            inputs.stamped(path, d),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
    print(
        d["ckan"],
        "Phase",
        d["phase"],
        len(d["cards"]),
        "evidence cards",
        len(d["sites"]),
        "sites",
        len(d["downloaded"]),
        "new DEM1A keys",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--towns", required=True, choices=[",".join(TOWNS)])
    p.add_argument("--phase", choices=["auto", "A", "B"], default="auto")
    p.add_argument("--max-new-tiles", type=int, default=5000)
    a = p.parse_args()
    require(3 <= a.max_new_tiles <= 5000, "tile cap")
    publish(run(a.phase, a.max_new_tiles))
