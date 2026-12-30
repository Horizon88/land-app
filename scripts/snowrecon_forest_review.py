"""Offline Run 131. Historical forest evidence only, no changes to live decisions."""

import argparse, csv, hashlib, io, json, math, shutil, socket, subprocess, tempfile, importlib.util
from collections import Counter, defaultdict
from pathlib import Path
from contextlib import contextmanager
from functools import lru_cache
from unittest.mock import patch
import shapely as sh
import numpy as np
import snowrecon_minyurin as forest
from snowrecon_niseko_coast import b, c, core, inputs, base, view, mid, require, ROOT
import snowrecon_yubari_ring as whole
import snowrecon_furano_rusutsu_fringe as fringe

TMP = Path("/tmp/sr131")
DAY = "9e0fed5ddeecd390b5f4f271592f4a9b0ef7c725"
LEGACY = "89f157ddec3c19c56913f2ff0a40d39152abcb39"
REPORT = ROOT / "docs/snowrecon_forest_review.json"
CSV = ROOT / "data/snowrecon_forest_review.csv"
EPSG = forest.ZONES["03"][1]


def guard():
    require(shutil.disk_usage("/").free > 3 * 1024**3, "disk floor")
    require(
        sum(
            x.stat().st_size
            for x in TMP.rglob("*")
            if x.is_file() and not x.is_symlink()
        )
        < 1024**3,
        "scratch cap",
    )


@contextmanager
def offline():
    def fail(*a, **kw):
        raise RuntimeError("offline only")

    with patch.object(socket.socket, "connect", fail), patch.object(
        socket.socket, "connect_ex", fail
    ), patch.object(socket.socket, "sendto", fail), patch.object(
        view, "allowed", fail
    ), view.guard(), patch.object(
        core, "transformer", lru_cache(64)(core.transformer)
    ):
        yield


def pinned(rev, file):
    # Prefer the merged copy when byte-identical. Never fetch a missing Git object.
    import os

    return subprocess.check_output(
        ["git", "show", rev + ":" + file],
        cwd=ROOT,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
    )


def dependencies():
    h = {}
    for rev, name in [
        (DAY, "scripts/snowrecon_day1.py"),
        (DAY, "docs/snowrecon_day1.json"),
        (LEGACY, "docs/snowrecon_legacy_rejudge.json"),
        (LEGACY, "data/snowrecon_legacy_rejudge_review.csv"),
        (LEGACY, "data/snowrecon_legacy_rejudge.csv"),
    ]:
        h[name] = pinned(rev, name)
    raw = h["scripts/snowrecon_day1.py"]
    require(
        hashlib.sha256(raw).hexdigest()
        == "5d143746a8d533c8b55ad49409e9b56af7ed7271782b6b1cce35a4e2457f0b31",
        "Run 130 code",
    )
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        p = Path(tmp) / "day1.py"
        p.write_bytes(raw)
        spec = importlib.util.spec_from_file_location("run130", p)
        day = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(day)
    day.SCRATCH = TMP
    return day, h


def rows(key):
    return list(
        csv.DictReader((ROOT / f"data/snowrecon_{key}.csv").read_text().splitlines())
    )


def census(day, h, regions):
    index = {}
    geoms = {}
    counts = {}
    aliases = {}

    def add(source, name, ident, lots, g=None):
        require(len(lots) > 0, "empty site")
        key = "+".join(sorted(lots))
        if g is not None:
            shape = c.digest(g)
            key = aliases.setdefault(shape, key)
            geoms[key] = g
        r = index.setdefault(
            key, dict(town=name, region=regions[name], lots=len(lots), refs=[])
        )
        require(name == r["town"], "town mismatch")
        tag = f"{source}/{ident}"
        if tag not in r["refs"]:
            r["refs"].append(tag)

    def assembly(source, name, ident, lots, pool):
        add(
            source,
            name,
            ident,
            lots,
            sh.union_all([sh.geometry.shape(pool[k]) for k in lots]),
        )

    for product in (inputs.BOOK95, inputs.CANDIDATE_BOOK, inputs.DECISIONS):
        data = b.read(product)
        for group in data.get("groups", data.get("cards")):
            for r in [group, *group.get("alternatives", [])]:
                g = sh.geometry.shape(r["map"]["base"])
                hashes = [
                    c.digest(sh.geometry.shape(p["geometry"]))
                    for p in r["map"]["parcels"]
                    if sh.geometry.shape(p["geometry"]).intersection(g).area
                    > sh.geometry.shape(p["geometry"]).area * 0.5
                ]
                add("book", r.get("town", r.get("municipality")), r["id"], hashes, g)
    sweet = b.read(inputs.SWEETGRASS_NISEKO)
    for r in sweet["trials"]:
        if r.get("outline") in sweet["sites"]:
            assembly(
                317,
                r["town"],
                r["outline"],
                r["lots"],
                {k: v["geometry"] for k, v in sweet["parcels"].items()},
            )
    counts[317] = len(rows("sweetgrass_niseko"))
    for pr, key, field in [
        (323, "verified_fringe", "lot"),
        (336, "sapporo_verified", "parcel_hash"),
        (343, "yubari_ring", "hash"),
    ]:
        pool = b.read(
            "docs/snowrecon_" + key + ("_cards" if pr == 343 else "") + ".json"
        )["shapes"]
        packet = rows(key)
        counts[pr] = len(packet)
        groups = defaultdict(list)
        for v in packet:
            groups[v["town"], v.get("site", v.get("outline"))].append(v[field])
        for (name, ident), keys in groups.items():
            assembly(pr, name, ident, keys, pool)
    d = b.read("docs/snowrecon_furano_verified_cards.json")
    for r in d["cards"]:
        assembly(331, r["town"], r["id"], r["lots"], d["shapes"])
    counts[331] = len(rows("furano_verified"))
    hb = b.read(inputs.HB035_TOMAMU)
    for r in hb["blocks"]:
        parts = [hb["lots"][i] for i in r["lots"]]
        assembly(
            341,
            hb["identity"]["town"],
            r["id"],
            [v["hash"] for v in parts],
            {v["hash"]: v["geometry"] for v in parts},
        )
    counts[341] = len(rows("hb035_tomamu_blocks"))
    d = whole.unpack(b.read(inputs.YUBARI_RING))
    sets = {
        x["id"]: x
        for t in d["towns"].values()
        for x in t.get("rows", [])
        if x.get("id")
    }
    review = rows("yubari_ring_review")
    counts["343-review"] = len(review)
    for r in review:
        k = r["lot_or_set"]
        name = r["town"]
        if r["source"] == "317":
            add(
                "343-review",
                name,
                k,
                [k],
                sh.geometry.shape(d["rejudged"]["parcels"][k]["geometry"]),
            )
        elif len(k) == 12:
            x = sets[k]
            add(
                "343-review",
                name,
                k,
                x["lots"],
                sh.geometry.shape(x["geometry"]) if x.get("geometry") else None,
            )
        else:
            add("343-review", name, k, [k])
    legacy = json.loads(h["docs/snowrecon_legacy_rejudge.json"])
    require(not legacy["sites"], "new legacy lookup")
    review = list(
        csv.DictReader(
            h["data/snowrecon_legacy_rejudge_review.csv"].decode().splitlines()
        )
    )
    counts["362-review"] = len(review)
    pool = {k: v["geometry"] for k, v in legacy["lots"].items()}
    for r in review:
        k = r["fingerprint"]
        name = r["town"]
        if k in legacy["cards"]:
            assembly("362-review", name, k, legacy["cards"][k]["lots"], pool)
        elif k in pool:
            add("362-review", name, k, [k], sh.geometry.shape(pool[k]))
        else:
            add("362-review", name, k, [k])
    for k, r in legacy["cards"].items():
        if r.get("audit") == "ok":
            assembly(362, r["town"], k, r["lots"], pool)
    for pr, path in [(354, inputs.NISEKO_COAST), (370, inputs.FURANO_RUSUTSU_FRINGE)]:
        q = b.read(path)
        require(not q.get("sites"), "new phase B rows")
        counts[pr] = 0
    for town in legacy["northern"]:
        wanted = {
            k
            for k, r in index.items()
            if r["town"] == town
            and k not in geoms
            and r["region"] in {x[0] for x in forest.ZONES.values()}
        }
        if not wanted:
            continue
        pin = legacy["archives"][town]
        path = base.CACHE / pin["filename"]
        require(view.digest(path) == pin["sha256"], "north archive")
        for g, _ in b.whole_lots(whole.fringe.stream(path)):
            k = c.digest(g)
            if k in wanted:
                geoms[k] = g
        require(wanted <= geoms.keys(), "north coverage")
    return index, geoms, counts


def hb026():
    return next(
        r for r in b.read(inputs.CANDIDATE_BOOK)["groups"] if r["id"] == "HB-026"
    )


def project(g):
    return core.to_metres(g, EPSG, 6668)


def geo(g):
    return sh.geometry.mapping(core.to_metres(g, 6668, EPSG))


def bearing(line):
    a, b = line.coords[0], line.coords[-1]
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 180


def angle(a, b):
    return min(abs(a - b), 180 - abs(a - b))


def segments(g):
    if g.geom_type in ("LineString", "LinearRing"):
        for a, b in zip(g.coords, list(g.coords)[1:]):
            if a != b:
                yield sh.LineString([a, b])
    elif hasattr(g, "geoms"):
        for sub in g.geoms:
            yield from segments(sub)


def flag(piece, edges, mean):
    return (
        "likely_misregistration"
        if edges.buffer(mean).covers(piece)
        else "interior_designation"
    )


def alignment(piece, lot_edges, stands):
    # Sample each distinct nearby register edge every metre. Count only parallel
    # matches whose perpendicular foot falls inside the corresponding lot edge.
    edges = sh.union_all(lot_edges)
    zone = piece.buffer(100)
    nearby = sh.union_all([g.boundary.intersection(zone) for g in stands])
    lines = list(segments(edges))
    offsets = []
    for line in segments(nearby):
        if line.length < 1:
            continue
        candidates = [
            l
            for l in lines
            if angle(bearing(l), bearing(line)) <= 10 and l.distance(line) <= 100
        ]
        for i in range(math.floor(line.length)):
            p = line.interpolate(i + 0.5)
            ds = [
                l.distance(p)
                for l in candidates
                if 0 < l.project(p) < l.length and l.distance(p) <= 100
            ]
            if ds:
                offsets.append(min(ds))
    require(offsets, "no matched segments")
    avg = math.fsum(offsets) / len(offsets)
    axis = max(
        segments(piece.minimum_rotated_rectangle.boundary), key=lambda l: l.length
    )
    edge = max(lines, key=lambda l: l.intersection(piece.buffer(1)).length)
    return dict(
        length_m=axis.length,
        axis_deg=bearing(axis),
        edge_deg=bearing(edge),
        delta_deg=angle(bearing(axis), bearing(edge)),
        lot_distance_m=piece.distance(edges),
        stand_distance_m=piece.distance(nearby),
        mean_offset_m=avg,
        samples=len(offsets),
        outside_band_m2=piece.difference(edges.buffer(avg)).area,
        flag=flag(piece, edges, avg),
    )


def diagnostic(day):
    hb = hb026()
    m = hb["map"]
    g = sh.geometry.shape(m["base"])
    local = project(g)
    # Expand the query for real nearby edges, never publish register attributes.
    window = local.buffer(100).envelope
    orig = day.compare_forest
    capture = []

    def collect(area, parts, a13):
        capture.extend(parts)
        return orig(local, parts, a13)

    with patch.object(day, "compare_forest", collect):
        stats = day.forest_overlay(
            forest.WORK / "03.zip", {"window": sh.geometry.shape(geo(window))}
        )["window"]
    piece = local.intersection(
        sh.union_all(
            [p for p, rows in capture if any(11 in codes for _, codes, _ in rows)]
        )
    )
    lots = {q["hash"]: project(sh.geometry.shape(q["geometry"])) for q in m["parcels"]}
    shares = []
    for q in m["parcels"]:
        p = lots[q["hash"]]
        clip = p.intersection(piece)
        shares.append(
            dict(
                q,
                overlap_m2=clip.area,
                percent=100 * clip.area / p.area,
                width_m=whole.width(clip),
                distance_m=p.distance(piece),
            )
        )
    paths = {
        "return": sh.geometry.shape(m["track"]),
        "cat": sh.LineString(m["cat"]),
        "tbar": sh.LineString(m["tbar"]),
        "station": sh.Point(hb["low"]),
    }
    roles = {}
    for key, line in paths.items():
        path = project(sh.force_2d(line))
        hit = path.intersection(piece)
        roles[key] = dict(
            distance_m=piece.distance(path),
            length_m=hit.length,
            area_m2=hit.area,
            intersects=not hit.is_empty,
            geometry=sh.geometry.mapping(sh.force_2d(line)),
        )
    nearby = base.bst.forest.load_kind(
        forest.A13, "hoan", g.envelope.buffer(0.012), simplify=False, windowed=True
    )
    a13 = sh.union_all([project(z) for z in nearby])
    dist = piece.distance(a13) if not a13.is_empty else math.inf
    return dict(
        stats=stats,
        lots=shares,
        piece=geo(piece),
        base_pct=100 * piece.area / local.area,
        roles=roles,
        alignment=alignment(
            piece, [p.boundary for p in lots.values()], [p for p, _ in capture]
        ),
        a13_distance_m=dist if dist <= 500 else None,
        a13=geo(a13.intersection(local.buffer(500))) if dist <= 500 else None,
    )


def alternatives(diag, env, parts):
    hb = hb026()
    lots = {p["hash"]: sh.geometry.shape(p["geometry"]) for p in diag["lots"]}
    refs = {c.digest(g): p for g, p, _ in parts}
    for p in diag["lots"]:
        require(
            all(refs[p["hash"]][k] == p[k] for k in ("所在", "地番")), "MOJ identity"
        )
    full = sh.geometry.shape(hb["map"]["base"])
    require(full.equals(sh.union_all(list(lots.values()))), "union")
    remaining = [p["hash"] for p in diag["lots"] if not p["overlap_m2"]]
    small = sh.union_all([lots[k] for k in remaining])
    require(
        small.geom_type == "Polygon" and project(small).area >= 30000, "remaining base"
    )
    cap = mid.Budget(TMP, 0)
    entries = []
    for key, g, clear, keys in [
        ("remove", small, small, remaining),
        ("ski", full, small, list(lots)),
        ("as-is", full, full, list(lots)),
    ]:
        tiles = view.keys(g)
        cap.acquire(tiles)
        require(set(tiles) <= cap.verified.keys(), "missing cached DEM")
        r = base.measure(
            (g, clear, {k: (str(cap.paths[k]), cap.verified[k]) for k in tiles})
        )
        r.update(
            id=key,
            lots=keys,
            town=hb["town"],
            clear_m2=project(clear).area,
            area_m2=project(g).area,
            needs=["allow_skithrough"] if key == "ski" else [],
        )
        if r.get("gate", "native") == "native":
            floor = b.floor

            def region(n, p, **kw):
                if kw["version"] != "v1":
                    return "fail"
                kw["region"] = "Shiribeshi"
                return floor(n, p, **kw)

            with patch.object(b, "floor", region), patch.object(
                base.lidar, "load", cap.load
            ), patch.object(base.lidar, "prefetch", lambda g: None):
                r["gate"] = whole.decide(r, g, env, cap)
            if "verify-doyu" in r.get("needs", []) and hb["town"] not in [
                m["name"]
                for district in b.read(inputs.DOYU_TABLE)["districts"].values()
                for m in district["municipalities"]
            ]:
                r["needs"].remove("verify-doyu")
        if key == "as-is":
            r["review"] = "forest_review"
        entries.append(r)
    shapes = {}
    with patch.object(base, "describe", whole.describe):
        neighbours = base.neighbours(entries, parts, env, shapes)
    fringe.access_cards(dict(cards={r["id"]: r for r in entries}, shapes=shapes))
    return dict(options=entries, neighbours=neighbours, dem=cap.verified)


def tomamu():
    import snowrecon_access as access

    d = b.read(inputs.HB035_TOMAMU)
    xy = sh.geometry.shape(d["lots"][0]["geometry"]).centroid.coords[0]
    return {k: access.distance(xy, p[-2:]) for k, p in d["destinations"].items()}


def category(width):
    return "sliver_review" if width <= whole.LIMIT else "forest_review"


def augment(stats):
    for p in stats["differences"]:
        p["percent"] = 100 * p["m2"] / stats["area_m2"]
        require(category(p["width_m"]) == p["review"], "classification")
    if stats["differences"] and all(
        p["review"] == "sliver_review" for p in stats["differences"]
    ):
        stats["status"] = "sliver_review"
    return stats


def packet(d):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        "lots fingerprint town region status area_m2 covered_m2 unmapped_m2 protected_m2 a13_m2 classes_m2 type_share differences references".split()
    )
    for k, v in d["footprints"].items():
        writer.writerow(
            [
                v["lots"],
                k,
                v["town"],
                v["region"],
                v["status"],
                *[
                    v.get(x)
                    for x in (
                        "area_m2",
                        "covered_m2",
                        "unmapped_m2",
                        "protected_m2",
                        "a13_m2",
                    )
                ],
                *[
                    (
                        json.dumps(v[x], ensure_ascii=False, separators=(",", ":"))
                        if x in v
                        else ""
                    )
                    for x in ("classes_m2", "type_share", "differences")
                ],
                " ".join(v["refs"]),
            ]
        )
    return buf.getvalue()


def analyse(day, h):
    guard()
    prior = json.loads(h["docs/snowrecon_day1.json"])["precheck"]
    require(
        view.digest(forest.A13) == prior["a13"]
        and view.digest(b.japan.N03) == prior["n03"],
        "national sources",
    )
    sources = {
        "commits": {"376": DAY, "362": LEGACY},
        "pinned": {k: hashlib.sha256(v).hexdigest() for k, v in h.items()},
        "register": {},
        "a13": prior["a13"],
        "n03": prior["n03"],
    }
    for code, (region, epsg) in forest.ZONES.items():
        path = forest.WORK / (code + ".zip")
        sha = view.digest(path)
        require(
            sha
            == inputs.MINYURIN_SOURCES[code][1]
            == prior["sources"][region]["sha256"],
            "forest zip",
        )
        sources["register"][region] = dict(filename=path.name, sha256=sha, epsg=epsg)
    diag = diagnostic(day)
    g = sh.geometry.shape(hb026()["map"]["base"])
    require(diag["stats"] == prior["forest"][c.digest(g)], "HB-026 replay")
    augment(diag["stats"])
    legacy = json.loads(h["docs/snowrecon_legacy_rejudge.json"])
    pin = legacy["archives"][hb026()["town"]]
    path = base.CACHE / pin["filename"]
    require(view.digest(path) == pin["sha256"], "MOJ checksum")
    sources["moj"] = {n: legacy["archives"][n] for n in [hb026()["town"], "幌加内町"]}
    window = g.buffer(0.003)
    parts = [
        (p, ref, pin["sha256"])
        for p, ref in b.whole_lots(whole.fringe.stream(path))
        if p.intersects(window)
    ]
    with patch.object(base, "TOWNS", {hb026()["town"]: None}):
        result = alternatives(diag, base.layers(), parts)
    guard()
    index, geoms, counts = census(day, h, day.regions())
    print("census", len(index), counts, flush=True)
    for code, (region, epsg) in forest.ZONES.items():
        guard()
        group = {k: geoms[k] for k, v in index.items() if v["region"] == region}
        print(region, len(group), flush=True)
        for k, x in day.forest_overlay(forest.WORK / (code + ".zip"), group).items():
            index[k].update(augment(x))
    for k, r in index.items():
        if r["region"] not in sources["register"]:
            r["status"] = "register_pending_day1"
        r["previous"] = k in geoms and c.digest(geoms[k]) in prior["forest"]
        r["refs"].sort()
    require(
        sum(v["previous"] for v in index.values()) == len(prior["forest"]),
        "baseline census",
    )
    return dict(
        sources=sources,
        diagnostic=diag,
        **result,
        hb035_km=tomamu(),
        counts=counts,
        footprints=dict(sorted(index.items(), key=lambda x: (x[1]["lots"], x[0]))),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    TMP.mkdir(exist_ok=True)
    guard()
    day, h = dependencies()
    with offline():
        d = analyse(day, h)
        CSV.write_text(packet(d))
        REPORT.write_text(
            json.dumps(
                inputs.stamped(inputs.FOREST_REVIEW, d),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            + "\n"
        )
        print("HB-026", d["diagnostic"]["alignment"])
        print(Counter(r["status"] for r in d["footprints"].values()))
    try:
        TMP.rmdir()
    except OSError:
        pass


if __name__ == "__main__":
    main()
