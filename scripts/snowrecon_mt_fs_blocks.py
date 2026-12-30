"""Forest-edge layout comparisons. No reservations or published tier changes."""

import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import requests
import shapely as sh
import snowrecon_easement_wa as ce
import snowrecon_neighbour_evidence as n
from shapely.ops import transform
from snowrecon_fs_edge_mt import edge
from snowrecon_id_counties_follow import cells_hit
from snowrecon_neighbour_evidence import read, save

W = Path(os.environ.get("SNOW_NEIGHBOUR_WORK", "/tmp/c39"))
DOC = n.ROOT / "docs/snowrecon_us/fs-edge"
OUT = DOC / "mt-corners"
IDS = [
    "FSE-12-MT-60E3C205A81184DA",
    "FSE-13-MT-40F05849CEF88824",
    "FSE-13-MT-E35FD609B5C6C5D3",
    "FSE-6-MT-13EA6937E34E8E9D",
    "FSE-40-MT-9E932E6F128AC778",
    "FSE-19-MT-5C0A3CA49977601A",
    "FSE-12-MT-E0EBF246D0D6F66C",
    "FSE-28-MT-BC5A753D7453A623",
    "FSE-32-MT-4143A39BE946148E",
]
rows = {
    x["snowrecon_id"]: x
    for x in read(DOC / "mt.json")["rows"]
    if x["snowrecon_id"] in IDS
}


def roots(k):
    return sorted(x.split(":")[-1] for x in rows[k]["lots"])


GET = requests.get


def metered(*args, **kw):
    n.guard()
    with GET(*args, **kw, stream=True, headers={"Accept-Encoding": "identity"}) as r:
        body = bytearray()
        while True:
            n.locked_reserve(16384)
            buf = r.raw.read(16384, decode_content=True)
            body.extend(buf)
            if not buf:
                break
        r._content = bytes(body)
        r._content_consumed = True
        return r


def collect_one(k):
    if (W / k).exists():
        return

    def fetch(where="1=1", box=None):
        for a, g in n.w.raw(n.ob.co.DNRC, [*n.ob.DNRC_FIELDS, "PropType"], where, box):
            yield (
                a["PARCELID"],
                g,
                n.ob.normalize(a["OwnerName"]),
                a["PropType"] in ("Vacant Land", "Improved Property"),
            )

    keys = roots(k)
    try:
        base = {
            i: (p, t)
            for i, p, t, _ in fetch("PARCELID IN ('" + "','".join(keys) + "')")
        }
        assert sorted(base) == keys
        area = sh.union_all([p for p, t in base.values()])
        seen = defaultdict(list)
        for i, g, t, private in fetch(box=area.buffer(0.00002).bounds):
            if not g.intersects(area):
                continue
            if not i or not re.fullmatch("[0-9]{17}", i):
                i = "unidentified-" + str(len(seen))
            seen[i].append((g, t, private))
        assert set(keys) <= set(seen)
        out = {}
        for i, parts in seen.items():
            q = sh.union_all([v[0] for v in parts])
            contact = {}
            for key, (p, t) in base.items():
                if i == key or not p.intersects(q):
                    continue
                common = transform(edge.xy, p.intersection(q))
                contact[key] = {"length_m": common.length, "area_m2": common.area}
            same = all(t and t == b for p, t in base.values() for _, b, _ in parts)
            out[i] = {
                "geometry": sh.geometry.mapping(q),
                "contact": contact,
                "parts": len(parts),
                "private": all(x[2] for x in parts),
                "same_owner": bool(same),
            }
        save(W / k, out)
        print(
            k,
            len(out),
            sum(x["same_owner"] for x in out.values()),
            [i for i in out if i.startswith("unidentified")],
            flush=True,
        )
    except (
        AssertionError,
        KeyError,
        ValueError,
        RuntimeError,
        requests.RequestException,
    ) as e:
        save(
            W / (k + ".pending"),
            {
                "status": "pending_retry",
                "source": n.ob.co.DNRC,
                "reason": type(e).__name__,
            },
        )
        print(k, "pending_retry", type(e).__name__, flush=True)


def collect():
    W.mkdir(exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    assert read(n.CLAIMS)
    with patch.object(requests, "get", metered), ThreadPoolExecutor(5) as pool:
        list(pool.map(collect_one, IDS))


def candidate(k, i, v):
    return i in roots(k) or (
        v["same_owner"]
        and v["private"]
        and i != "99999999999999999"
        and not i.startswith("unidentified")
        and any(x["length_m"] > 0 for x in v["contact"].values())
    )


def acquire():
    for k in IDS[:7]:
        if not (W / k).exists() or (W / (k + ".npy")).exists():
            continue
        d = read(W / k)
        p = sh.union_all(
            [
                sh.geometry.shape(v["geometry"])
                for i, v in d.items()
                if candidate(k, i, v)
            ]
        )
        n.download((k, n.row(k, p)))


def overlays(k):
    d = read(W / k)
    area = sh.union_all(
        [sh.geometry.shape(v["geometry"]) for i, v in d.items() if candidate(k, i, v)]
    )
    for src, url in [("CE", ce.STATE), ("state", n.ob.mt.MT + "2")]:
        try:
            ce.query(
                k + src,
                url,
                "OBJECTID",
                geometry=",".join(map(str, area.buffer(0.0002).bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="1=1",
            )
        except (requests.RequestException, ValueError) as ex:
            print(k, src, type(ex).__name__, flush=True)


def overlay():
    ce.W = W
    with patch.object(requests, "get", metered), ThreadPoolExecutor(4) as pool:
        list(pool.map(overlays, IDS))


def polys(k, suffix):
    return sh.union_all(
        [
            edge.polygon(transform(edge.xy, sh.geometry.shape(f["geometry"])))
            for f in read(W / (k + suffix))
        ]
    )


def connected(p, q):
    return p.intersection(q).length > 0


def plan(k, trees):
    d = read(W / k)
    fee, forest, tribe = trees
    candidates = {
        i: edge.polygon(transform(edge.xy, sh.geometry.shape(v["geometry"])))
        for i, v in d.items()
        if candidate(k, i, v)
    }
    all_land = sh.union_all(list(candidates.values()))
    extent = all_land.buffer(20).envelope
    nf = edge.clip(forest, extent)
    public = sh.union_all([edge.clip(fee, extent), polys(k, "state")])
    archive = ce.mt.belt.CACHE / "mt.zip"
    with edge.fiona.open(
        "/vsizip/" + str(archive) + "/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Easement_State_MT",
        include_fields=[],
    ) as src:
        pad = sh.union_all(
            [
                edge.polygon(sh.geometry.shape(f.geometry))
                for f in src.filter(bbox=extent.bounds)
            ]
        )
    state = polys(k, "CE")
    conservation = sh.union_all([state, pad])
    lots = {}
    for i, v in sorted(d.items()):
        p = edge.polygon(transform(edge.xy, sh.geometry.shape(v.pop("geometry"))))
        v["area_m2"] = p.area
        if i not in candidates:
            v["reason"] = (
                "unidentified"
                if i.startswith("unidentified") or i == "99999999999999999"
                else "public or unverified class"
                if not v["private"]
                else "no matching record"
                if not v["same_owner"]
                else "corner only"
            )
            continue
        shared = p.intersection(public)
        overlap = n.ob.overlap(p, shared)
        if overlap:
            overlap["bounds_5070"] = overlap.pop("bounds_utm12")
        v.update(overlap=overlap, forest_contact_m=edge.public_contact(p, nf, 5))
        if not v["private"] or not v["same_owner"]:
            v["reason"] = "unverified parent"
            continue
        if len(tribe.query(p, predicate="intersects")):
            v["reason"] = "tribal"
            continue
        if overlap and overlap["status"] != "strip":
            v["reason"] = "boundary_review"
            continue
        q = edge.polygon(p.difference(public))
        v["reason"] = "parent" if i in roots(k) else "eligible"
        lots[i] = q
    graph = {
        i: {j for j in lots if i != j and connected(lots[i], lots[j])} for i in lots
    }
    groups = sorted(set(n.ob.groups(graph)), key=lambda x: (len(x), x))
    plans = {}
    for ids in groups:
        p = sh.union_all([lots[i] for i in ids])
        gross = sh.union_all([candidates[i] for i in ids])

        def pct(g, gross=gross):
            return min(100, 100 * g.intersection(gross).area / gross.area)

        plans[n.key(ids)] = {
            "easement_pct": pct(conservation),
            "state_pct": pct(state),
            "pad_pct": pct(pad),
            "area_m2": p.area,
            "connected": p.geom_type == "Polygon",
        }
    save(
        W / (k + ".plan"),
        {
            "neighbours": d,
            "graph": {i: sorted(v) for i, v in graph.items()},
            "layouts": plans,
        },
    )
    save(
        W / (k + ".geom"),
        {"nf": nf.wkb_hex, "lots": {i: v.wkb_hex for i, v in lots.items()}},
    )
    print(
        k,
        len(lots),
        Counter(i.count("+") + 1 for i in plans),
        [i for i in roots(k) if i not in lots],
        sum(x["connected"] for x in plans.values()),
        flush=True,
    )


def plans():
    ce.mt.W = W
    ce.mt.configure()
    trees = edge.layers("mt")
    for k in IDS:
        if (W / k).exists():
            plan(k, trees)


@lru_cache(None)
def geometry(k):
    d = read(W / (k + ".geom"))
    return {
        i: sh.from_wkb(bytes.fromhex(v)) for i, v in d["lots"].items()
    }, sh.from_wkb(bytes.fromhex(d["nf"]))


def job_for(k, ids):
    lots, _ = geometry(k)
    p = transform(edge.ll, sh.union_all([lots[i] for i in ids]))
    return dict(n.row(k, p), floor_m=rows[k]["floor_m"])


@lru_cache(None)
def road_network(k):
    p = transform(edge.ll, sh.union_all(list(geometry(k)[0].values())))
    return n.roads(p, p.centroid.x)


def run(item):
    n.WORK = W
    k, key = item
    out = W / (key + ".result")
    if out.exists() and "cat_hits" in read(out):
        return
    n.guard()
    job = job_for(k, key.split("+"))
    original = n.audit.analyse
    raw = {}

    def capture(row, grid):
        raw.update(original(row, grid))
        z, t = grid
        _, p, _ = n.audit.route.project(row)
        mask = n.audit.geometry_mask([p], z.shape, t, invert=True)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
        _, sus = n.audit.route.terrain.steep_runs(z, mask & (slope > 35), t.a)
        raw["sus"] = sus
        raw["t"] = t
        return raw

    def trace():
        r = n.evaluate(job)
        if r and r.get("status") == "measured":
            fwd = n.w.projector(job["lon"])[0]

            def hits(path):
                if not path:
                    return None
                pts = [
                    int(
                        np.ravel_multi_index(
                            n.audit.rio.transform.rowcol(raw["t"], *fwd(*pt)),
                            raw["sus"].shape,
                        )
                    )
                    for pt in path["polyline"]
                ]
                return cells_hit(pts, raw["sus"])

            r.update(
                cat_hits=hits(raw["cat"]),
                return_hits=hits(raw["return_line"]),
                pct_35p=raw["pct_35p"],
            )
            if r["cat_hits"] != 0 or r["return_hits"] != 0:
                r.update(assessment="fail", shortfall=None)
            r["steep_review"] = (
                not raw["gates"]["steep"]["pass"]
                and r["cat_clear"]
                and r["return_clear"]
                and r["cat_hits"] == r["return_hits"] == 0
            )
        return r

    network = road_network(k)
    with (
        patch.object(n, "roads", lambda p, x: network),
        patch.object(n.audit, "analyse", capture),
    ):
        result = trace()
        if not result or result["status"] != "measured":
            print(k, key, "missing grid or roads", flush=True)
            return

        def paths():
            return {
                p: raw[p]["polyline"] if raw[p] else [] for p in ("cat", "return_line")
            }

        lines = paths()
        if (
            result["assessment"] == "fail"
            and raw["sus"].any()
            and (result["cat_hits"] or result["return_hits"] or not result["cat_clear"])
        ):
            links = n.audit.route.links
            safe = ~raw["sus"]
            with patch.object(
                n.audit.route, "links", lambda z, m, p, t: links(z, m & safe, p, t)
            ):
                retry = trace()
            if retry["assessment"] != "fail":
                retry["original"] = result
                result = retry
                lines = paths()
            else:
                result["retry"] = {
                    "assessment": retry["assessment"],
                    "cat_hits": retry["cat_hits"],
                    "return_hits": retry["return_hits"],
                    "return_m": retry["return_m"],
                }
    save(W / (key + ".paths"), lines)
    save(out, result)
    print(k, key, result["assessment"], result["return_m"], flush=True)


def measure(indices):
    from multiprocessing import get_context

    jobs = []
    for idx in indices:
        k = IDS[int(idx)]
        assert k in IDS[:7]
        if not (W / (k + ".npy")).exists():
            continue
        for key, v in read(W / (k + ".plan"))["layouts"].items():
            if v["connected"] and (key.count("+") < 3 or key == n.key(roots(k))):
                jobs.append((k, key))
    with get_context("spawn").Pool(int(os.getenv("C39_WORKERS", "2"))) as pool:
        pool.map(run, jobs, chunksize=1)


def high(k):
    lots, nf = geometry(k)
    job = job_for(k, list(lots))
    info = read(W / (k + ".info"))
    z = np.load(W / (k + ".npy"), mmap_mode="r")
    t = n.audit.Affine(3, 0, info["bounds"][0], 0, -3, info["bounds"][3])
    fwd, inv, _ = n.w.projector(job["lon"])
    lines = road_network(k)
    forest = transform(fwd, transform(edge.ll, nf))
    out = {}
    for i, q in lots.items():
        poly = transform(fwd, transform(edge.ll, q))
        mask = n.audit.geometry_mask([poly], z.shape, t, invert=True)
        out[i] = {"road_m": poly.distance(lines), "high": None}
        if not mask.any() or nf.is_empty:
            continue
        band = n.audit.geometry_mask([forest.buffer(5.1)], z.shape, t, invert=True)
        cells = np.flatnonzero(mask & band & np.isfinite(z))
        for j in cells[np.argsort(-z.flat[cells], kind="stable")]:
            y, x = divmod(int(j), z.shape[1])
            pt = sh.Point(t * (x + 0.5, y + 0.5))
            ll = transform(inv, pt)
            point = transform(edge.xy, ll)
            gap = point.distance(nf)
            if gap <= 5 and q.covers(point):
                out[i]["high"] = {
                    "z_m": float(z.flat[j]),
                    "lat": ll.y,
                    "lon": ll.x,
                    "forest_gap_m": gap,
                    "edge_m": point.distance(q.boundary),
                }
                break
    save(W / (k + ".high"), out)
    print(
        k,
        [(i, round(x["high"]["z_m"])) for i, x in out.items() if x["high"]],
        flush=True,
    )


def distances():
    folder = Path(
        os.environ.get("SNOW_ACCESS", Path.home() / ".cache/snowrecon/story/access")
    )
    n.access.sources(folder)
    items = []
    for k in IDS:
        d = read(W / k)
        for key in read(W / (k + ".plan"))["layouts"]:
            p = sh.union_all(
                [sh.geometry.shape(d[i]["geometry"]) for i in key.split("+")]
            )
            items.append((key, None, None, sh.geometry.mapping(p)))
    data = n.access.build(folder, [("audit", items)])
    save(W / "travel", {key: n.travel(data, key) for key in data["plots"]})


def highest(values):
    valid = [i for i, v in values.items() if v["high"] is not None]
    return max(valid, key=lambda i: (values[i]["high"]["z_m"], i)) if valid else None


def extended(k):
    plan = read(W / (k + ".plan"))["layouts"]
    features = read(W / (k + ".high"))
    top = highest(features)
    parent = set(roots(k))
    # Keep parent plus each single extension and test the larger layouts
    # that supply a forest top and one of the original return/road lots.
    roles = {
        rows[k][f].split(":")[-1] for f in ("return_lot", "road_lot") if rows[k].get(f)
    }
    for key, v in plan.items():
        ids = set(key.split("+"))
        if not v["connected"] or len(ids) <= 3:
            continue
        if (
            parent <= ids
            and len(ids) <= len(parent) + 1
            or top in ids
            and roles <= ids
            and ids & parent
        ):
            yield key


def expand(indices):
    from multiprocessing import get_context

    jobs = []
    for idx in indices:
        k = IDS[int(idx)]
        jobs.extend((k, i) for i in extended(k))
    with get_context("spawn").Pool(int(os.getenv("C39_WORKERS", "2"))) as pool:
        pool.map(run, jobs, chunksize=1)


def parity():
    k = IDS[0]
    key = n.key(roots(k))
    original = n.evaluate(job_for(k, roots(k)))
    ours = read(W / (key + ".result"))
    assert all(ours[field] == v for field, v in original.items())
    save(W / "parity", {"site": k, "layout": key, "reference": original})


def rank(key, v):
    return (
        key.count("+") >= 3,
        not v["road_link"]["connected"],
        v["assessment"] == "discretion",
        v["steep_review"],
        -v["return_m"],
        key.count("+"),
        v["road_m"],
        -v["days"],
    )


def label(v):
    if v["assessment"] == "pass":
        return "terrain gates met"
    return v["assessment"] + (
        " · steep terrain review"
        if v["steep_review"] and v["assessment"] == "discretion"
        else ""
    )


def describe(v):
    short = v["shortfall"]
    detail = (
        f" ({short['gate']} {short['value']} m, {-short['margin']} m short of {short['threshold']} m)"
        if short
        else ""
    )
    return (
        f"{label(v)} · {v['vertical_m']} m above floor · {v['return_m']} m return"
        + detail
        + f" · {v['steep_max_run_m']:.1f} m steep run · {v['pct_35p']:.2f}% ≥35° · road gap {v['road_m']:.1f} m · "
        + (
            "road link traced"
            if v["road_link"]["connected"]
            else "road link unresolved"
        )
        + f" · {v['days']:.2f} days · {v['easement_pct']:.4f}% mapped easement"
    )


def publish():
    n.guard()
    OUT.mkdir(exist_ok=True)
    # Fail before writing cards if a measured layout lacks either evidence file.
    for k in IDS:
        if not (W / k).exists():
            raise RuntimeError(f"{k} pending_retry (DNRC)")
        if k in IDS[-2:]:
            continue
        large = set(extended(k))
        for key, item in read(W / (k + ".plan"))["layouts"].items():
            if item["connected"] and (key.count("+") < 3 or key in large):
                for suffix in (".paths", ".result"):
                    if not (W / (key + suffix)).exists():
                        raise RuntimeError(f"{k} {key} pending_retry (layout)")
    travel = read(W / "travel")
    claims = read(n.CLAIMS)
    assert len(claims) == len({frozenset(k.split("+")) for k in claims})
    registry = {
        r[0]: r[1]
        for line in (DOC.parent / "land-screen.js").read_text().splitlines()
        if line.strip().startswith('["')
        for r in [json.loads(line.strip().rstrip(","))]
    }
    cards = {}
    handoff = []
    for k in IDS:
        root = n.key(roots(k))
        d = read(W / (k + ".plan"))
        layouts = d["layouts"]
        waiting = k in IDS[-2:]
        features = {} if waiting else read(W / (k + ".high"))
        top = highest(features)
        if not waiting:
            private, nf = geometry(k)
            for i, f in features.items():
                h = f["high"]
                if not h:
                    continue
                pt = transform(edge.xy, sh.Point(h["lon"], h["lat"]))
                assert private[i].covers(pt) and pt.distance(nf) <= 5
                h["forest_point_5070"] = list(sh.shortest_line(pt, nf).coords[-1])
        larger = set() if waiting else set(extended(k))
        d.update(
            parent=k,
            block_id=rows[k]["block_id"],
            parent_lots=roots(k),
            floor_m=rows[k]["floor_m"],
            published_return_m=rows[k]["return_m"],
            published_tier=rows[k]["tier"],
            parent_land_status=registry[k],
            highest_edge_lot=top,
            terrain=features,
            source=None if waiting else read(W / (k + ".info")),
        )
        for key, v in layouts.items():
            ids = key.split("+")
            v.update(travel_km=travel[key])
            if waiting:
                v.update(status="awaiting_lidar")
            elif not v["connected"]:
                v.update(status="disconnected")
            elif len(ids) > 3 and key not in larger:
                v.update(status="outside larger-layout rule")
            else:
                result = read(W / (key + ".result"))
                assert result["status"] == "measured" and k in result["windows"]
                v.update(result)
                v["edge_lot"] = highest({i: features[i] for i in ids})
                v["road_lot"] = min(ids, key=lambda i: features[i]["road_m"])
                trace = read(W / (key + ".paths"))["return_line"]
                v["return_lots"] = [
                    i
                    for i in ids
                    if len(trace) > 1
                    and private[i].intersects(transform(edge.xy, sh.LineString(trace)))
                ]
        measured = {key: v for key, v in layouts.items() if v["status"] == "measured"}
        options = {
            key: v
            for key, v in measured.items()
            if top in key.split("+")
            and v["assessment"] in ("pass", "discretion", "steep terrain review")
            and set(key.split("+")) & set(roots(k))
        }
        baseline = measured.get(root)
        best = (
            min(options, key=lambda key: rank(key, options[key])) if options else None
        )
        improved = bool(
            best
            and best != root
            and (
                baseline["assessment"] == "fail"
                or rank(best, options[best]) < rank(root, baseline)
            )
        )
        outcome = (
            "awaiting_lidar"
            if waiting
            else "block_improvement"
            if improved
            else "no_eligible_neighbours"
            if not set(d["graph"]) - set(roots(k))
            else "no_better_layout"
        )
        selected = best if improved else root
        d.update(
            outcome=outcome,
            best_high_corner=best,
            selected=selected,
            comparison_routes={
                key: read(W / (key + ".paths"))
                for key in sorted({root, best} - {None})
                if key in measured
            },
        )
        d["alternative_checks"] = {
            "record_type": "unknown",
            "limits": "unknown",
            "winter_road": "unknown",
            "legal_access": "unknown",
            "sale": "unknown",
            "easement_terms": "unknown",
            "resort_or_club": "pending independent check",
        }
        if improved and d["parent_land_status"] == "no resort or club evidence":
            v = options[best]
            handoff.append(
                dict(
                    parent=k,
                    lots=best.split("+"),
                    **{
                        field: v[field]
                        for field in (
                            "assessment",
                            "vertical_m",
                            "return_m",
                            "steep_max_run_m",
                            "road_m",
                            "road_link",
                            "cat_hits",
                            "return_hits",
                            "days",
                            "easement_pct",
                            "travel_km",
                            "shortfall",
                            "steep_review",
                        )
                    },
                    checks=d["alternative_checks"],
                )
            )
        save(OUT / (k + ".json"), d)
        lines = [
            f"{len(set(d['neighbours']) - set(roots(k)))} adjoining lots · {len(layouts)} connected sets enumerated · {len(measured)} measured"
        ]
        if not waiting:
            lines += ["Parent replay · " + " + ".join(roots(k)), describe(baseline)]
            if top:
                h = features[top]["high"]
                lines += [
                    f"High corner · {top} · {h['z_m']:.1f} m elevation · {h['forest_gap_m']:.2f} m from national forest"
                ]
            if best == root:
                lines += ["Parent remains the best high-corner layout."]
            if best and best != root:
                lines += [
                    "Highest forest edge · " + " + ".join(best.split("+")),
                    describe(options[best]),
                ]
                if not improved:
                    lines += ["This alternative does not outrank the parent."]
                t = options[best]["travel_km"]
                lines += [
                    f"Straight-line km · strip {t['strip']} · public airport {t['public']} · airline {t['airline']} · major {t['major']} · town {t['town']} · city 50k {t['city50k']} · 100k {t['city100k']}"
                ]
            elif not best:
                lines += ["No qualifying layout at the highest forest edge."]
            lines += [
                "Terrain comparison only. Mapped roads do not establish a right of access. Title, easement terms, winter maintenance, sale and resort status remain unverified for alternatives."
            ]
        else:
            lines += ["Waiting for 1 m coverage. No terrain verdict."]
        for i, v in d["neighbours"].items():
            if v.get("overlap"):
                x = v["overlap"]
                lines += [
                    f"{i} · {x['status'].replace('_', ' ')} · {x['max_depth_m']} m deep · {x['area_m2']} m² excluded"
                ]
        cards[k] = {"outcome": outcome, "lines": lines}
        print(k, outcome, len(measured), best, flush=True)
    save(OUT / "cards.json", cards)
    save(OUT / "handoff.json", handoff)
    if not (W / "end_free").exists():
        save(W / "end_free", n.guard())
    save(
        OUT / "audit.json",
        {
            "start_disk": (W / "disk").read_text().splitlines()[-1].split()[3],
            "meter_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
            "free_bytes": read(W / "end_free"),
            "parity": read(W / "parity"),
            "pad_sha256": ce.mt.belt.PAD_SHA,
            "conservation": ce.STATE,
            "state_public": n.ob.mt.MT + "2",
            "cadastre": n.ob.co.DNRC,
        },
    )


def main():
    import argparse
    import shutil

    commands = {
        "collect": collect,
        "overlay": overlay,
        "plans": plans,
        "acquire": acquire,
        "distances": distances,
        "parity": parity,
        "publish": publish,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*commands, "high", "measure", "expand"])
    parser.add_argument("indices", nargs="*", type=int)
    args = parser.parse_args()
    if any(i not in range(7) for i in args.indices):
        parser.error("Expected site index 0–6")
    n.WORK = W
    W.mkdir(exist_ok=True)
    n.guard()
    if not (W / "disk").exists():
        (W / "disk").write_text(f"start disk available {shutil.disk_usage(W).free}")
    if args.stage == "high":
        for k in IDS[:7]:
            if (W / (k + ".npy")).exists() and not (W / (k + ".high")).exists():
                high(k)
    elif args.stage in ("measure", "expand"):
        (measure if args.stage == "measure" else expand)(args.indices or range(7))
    else:
        commands[args.stage]()


if __name__ == "__main__":
    main()
