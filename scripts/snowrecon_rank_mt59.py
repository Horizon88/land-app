"""Montana follow-ups and R0-first triage. In-memory comparisons only."""

import itertools, json, os, subprocess, sys
from functools import lru_cache
from unittest.mock import patch
from pathlib import Path
import requests
import numpy as np
import snowrecon_rank_mt53 as old
from snowrecon_rank_mt53 import rb, b, n, e, sh, transform, save, read
import snowrecon_rank_nw as nw
import snowrecon_top_leads as top

W = e.ROOT / ".west/r59"
OUT = e.D / "snowrecon_us_rank_mt59"
CARD = e.DOC / "rank-mt59.json"
PRIOR = read(old.OUT / "sites.json")
O = PRIOR["MT-O19"]
PIN = "25fccc25e889b503e0a6417bb82faae57ff99324"
RANKS = (133, 135, 137, 140, 141, 145, 150, 154, 155, 159, 160, 162, 166, 167, 168, 170)


@lru_cache(None)
def pinned(lane, name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", f"{PIN}:data/snowrecon_us_rank_mt{lane}/{name}.json"],
            cwd=e.ROOT,
        )
    )


TRIPLE = "13187103101010000 13187110101010000 13187115101010000".split()
PAIR = TRIPLE[:2]
HIGH = TRIPLE[-1]
D = W / "higher"


def init():
    old.W = W
    old.init()


def query(url, **params):
    r = rb.checked(url, params=dict(f="json", **params), timeout=60)
    r.raise_for_status()
    d = r.json()
    if "error" in d or d.get("exceededTransferLimit"):
        raise ValueError(str(d.get("error", {}).get("code", "page limit")))
    return d


def lands(uid):
    folder = W / uid
    folder.mkdir(exist_ok=True)
    with patch.object(b, "W", folder), patch.object(
        b.mt, "metered", rb.checked
    ), patch.object(
        sh, "from_geojson", lambda txt: sh.force_2d(sh.geometry.shape(json.loads(txt)))
    ):
        b.land()


def width(cut):
    # Diameter of the largest inscribed disk, including disconnected slivers.
    lo, hi = 0.0, max(sh.bounds(cut)[2:] - sh.bounds(cut)[:2])
    while hi - lo > 0.0000005:
        mid = (lo + hi) / 2
        if cut.buffer(-mid, quad_segs=128).is_empty:
            hi = mid
        else:
            lo = mid
    return 2 * lo


def compare_sources(folder, lot, dest, surface=None):
    g = sh.geometry.shape(read(folder / "geo")[lot])
    fn = n.w.projector(g.centroid.x)[0]
    p = transform(fn, g)
    layers = {
        k: sh.union_all([sh.geometry.shape(v["geometry"]) for v in read(folder / k)])
        for k in ("pad", "state")
    }
    layers["sma"] = sma(g) if surface is None else surface
    result = {}
    for k, layer in layers.items():
        cut = transform(fn, g.intersection(layer))
        stats = n.ob.overlap(p, cut)
        result[k] = dict(
            area_m2=cut.area,
            depth_m=stats["max_depth_m"] if stats else 0,
            width_m=width(cut) if cut.area else 0,
        )
    print(result)
    save(W / dest, result)


def sma(g):
    svc = top.SMA + "/query"
    features = query(
        svc,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, g.bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="1=1",
        outFields="ADMIN_AGENCY_CODE",
        returnGeometry="false",
        returnIdsOnly="true",
    )["objectIds"]
    print("SMA objects", len(features), flush=True)
    pieces = []
    for oid in features:
        r = rb.checked(
            svc,
            params=dict(
                f="geojson",
                objectIds=oid,
                returnGeometry="true",
                outFields="ADMIN_AGENCY_CODE",
                outSR=4326,
            ),
            timeout=80,
        )
        r.raise_for_status()
        item = r.json()["features"][0]
        code = item["properties"]["ADMIN_AGENCY_CODE"]
        print(code, flush=True)
        if code not in ("PVT", "UNK", "Private", "Unk", "P", "PRIVATE", None):
            pieces.append(
                sh.make_valid(
                    sh.clip_by_rect(
                        sh.geometry.shape(item["geometry"]), *g.buffer(0.003).bounds
                    )
                )
            )
    return sh.union_all(pieces)


def permitted(layers):
    return bool(layers) and all(
        v["depth_m"] <= 5 and v["width_m"] <= 5 for v in layers.values()
    )


def prepare():
    geo = rb.collect(dict(id="selected", lots=TRIPLE))
    assert read(W / "selected.ledger") == pinned(58, "alternate")["ledger"]
    D.mkdir(exist_ok=True)
    save(D / "geo", geo)
    lands("higher")


def require_floor(f, expected=None):
    if not old.allowed(O, f, {}) or (expected is not None and f["floor_m"] != expected):
        raise ValueError("No matching R0 floor")


def grid():
    with patch.object(b, "W", D):
        geo = b.polygons()
    f = old.fit(sh.union_all([geo[i] for i in TRIPLE]))
    ref = pinned(58, "alternate")["forest"]["grid"]
    require_floor(f, pinned(58, "alternate")["comparison"]["fit"]["floor_m"])
    save(W / "jobs", {"higher": n.row("higher", sh.union_all(list(geo.values())))})
    save(W / "higher.json", [w["url"] for w in ref["windows"]])
    rb.disk()
    e.acquire("higher")
    meta = read(W / "higher.info")
    assert (
        meta["sha256"] == ref["sha256"]
        and meta["windows"] == ref["windows"]
        and not meta["missing"]
    )
    for suffix in [".info", ".npy"]:
        if not (D / ("block" + suffix)).exists():
            os.link(W / ("higher" + suffix), D / ("block" + suffix))


def sources():
    for i in read(D / "geo"):
        dest = i + ".sources"
        if i in pinned(58, "alternate")["boundary"]:
            save(W / dest, pinned(58, "alternate")["boundary"][i]["sources"])
        elif not (W / dest).exists():
            compare_sources(D, i, dest)


TRIM = "trimmed_footprint"


def eligible(ids, ledger, layers):
    return (
        bool(ids)
        and len(ids) <= 5
        and all(
            ledger[i]["block"] == "selected"
            and ledger[i]["reason"] in ("parent", "eligible")
            and set(layers[i]) == {"pad", "sma", "state"}
            and permitted(layers[i])
            for i in ids
        )
    )


def evaluate(d, key, p, z, t, roads):
    f = old.fit(p)
    assert old.allowed(O, f, {})
    rb.disk()
    _, poly, _ = b.a.route.project(n.row(key, p))
    l, bot, r, top_y = poly.buffer(60).bounds
    x, y = t.c, t.f
    i = max(0, int((y - top_y) // 3) * 3)
    j = max(0, int((l - x) // 3) * 3)
    sub = z[i : int(np.ceil((y - bot) / 3)) * 3, j : int(np.ceil((r - x) / 3)) * 3]
    row = nw.measure(d, key, p, sub, t * b.a.Affine.translation(j, i), roads)
    if row.get("routes", {}).get("return", {}).get("line"):
        base = sh.Point(row["routes"]["return"]["line"]["polyline"][-1])
        row["base_road_gap_m"] = transform(n.w.projector(base.x)[0], base).distance(
            roads
        )
    print(
        key,
        row.get("assessment"),
        row.get("return_m"),
        row.get("vertical_m"),
        row.get("days"),
        flush=True,
    )
    return row


def raster(d):
    meta = read(d / "block.info")
    x, _, _, y = meta["bounds"]
    return np.load(d / "block.npy", mmap_mode="r"), b.a.Affine(1, 0, x, 0, -1, y)


def measure():
    z, t = raster(D)
    with patch.object(b, "W", D):
        geo = b.geometry()
    ledger = read(W / "selected.ledger")
    layers = {i: read(W / (i + ".sources")) for i in geo}
    clipped, info = nw.private(D, geo, z, t)
    choices = sorted(i for i in geo if i not in PAIR and eligible([i], ledger, layers))
    print("choices", choices)
    assert len(choices) == 3
    pad = sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(D / "pad")])
    removed = transform(
        n.w.projector(geo[HIGH].centroid.x)[0], geo[HIGH].intersection(pad)
    ).area
    assert abs(removed - layers[HIGH]["pad"]["area_m2"]) < 0.01
    roads = n.roads(sh.union_all(list(geo.values())), geo[HIGH].centroid.x)
    jobs = []
    rows = {}
    for size in range(4):
        for more in itertools.combinations(choices, size):
            ids = sorted([*PAIR, *more])
            assert eligible(ids, ledger, layers) and b.connection(ids, geo)["connected"]
            rows[n.key(ids)] = ids
    rows[TRIM] = TRIPLE
    for key, ids in rows.items():
        p = sh.union_all([clipped[i] for i in ids])
        if key == TRIM:
            p = sh.union_all([clipped[i] for i in PAIR] + [geo[HIGH].difference(pad)])
        jobs.append([key, None, None, sh.geometry.mapping(p)])
        dest = D / (key + ".result")
        if not dest.exists():
            save(dest, evaluate(D, key, p, z, t, roads))
        row = read(dest)
        assert not row["missing"] and row["fit"]["floor_m"] == O["fit"]["floor_m"]
        row.update(
            lots=ids,
            forest_m=min(info[i]["forest_m"] for i in ids),
            corner=next((info[i]["high"] for i in ids if info[i]["high"]), None),
            claim=False,
        )
        if key == TRIM:
            row.update(
                removed_m2=removed,
                status=TRIM,
                terrain_only=row.pop("assessment"),
                assessment=TRIM,
                requires="survey / lot-line adjustment",
                site=False,
            )
        rows[key] = row
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    for k, r in rows.items():
        r["getting_there_km"] = n.travel(access, k)
    save(
        W / "alternatives",
        dict(layouts=rows, layers=layers, grid=read(D / "block.info"), ledger=ledger),
    )


def sites():
    return [s for s in read(W / "ranks")["sites"] if s["rank"] in RANKS]


def decks():
    return {
        r["snowrecon_id"]: r
        for tab in ["panhandle", "mt-assemblies-3"]
        for r in read(e.DOC / tab / "index.json")["rows"]
    }


def floors():
    index = decks()
    geo = {
        r["properties"]["parcel"]: sh.geometry.shape(r["geometry"])
        for r in read(e.ROOT / "docs/mt_parcels.geojson")["features"]
    }
    fits = {}
    for s in sites():
        uid = s["id"]
        p = (
            sh.geometry.shape(index[uid]["geometry"])
            if uid in index
            else geo[s["lots"][0]]
        )
        f = fits[uid] = old.fit(p)
        print(uid, f["n"], f["r2"], f["floor_m"], flush=True)
    save(W / "fits", fits)


def blocks():
    from snowrecon_rule10_us34 import classify

    fits = read(W / "fits")
    assert len(fits) == len(RANKS)
    out = {}
    for s in sites():
        if not old.allowed(s, fits[s["id"]], {}):
            continue
        rec = query(
            b.URL + "/query",
            where="PARCELID IN (" + ",".join(map(repr, s["lots"])) + ")",
            outFields="PARCELID,OwnerName",
            returnGeometry="false",
        )
        groups = {}
        for x in rec["features"]:
            a = x["attributes"]
            key = n.ob.normalize(a["OwnerName"])
            assert key
            groups.setdefault(key, []).append(a["PARCELID"])
        assert sorted(sum(groups.values(), [])) == sorted(s["lots"])
        for j, (key, ids) in enumerate(
            sorted(groups.items(), key=lambda kv: min(kv[1]))
        ):
            name = f"r{s['rank']}-{j}"
            g = rb.collect(dict(id=name, lots=sorted(ids)))
            out[name] = dict(
                rank=s["rank"],
                roots=sorted(ids),
                classification=classify(key),
                geo=g,
                ledger=read(W / (name + ".ledger")),
            )
            print(name, sorted(ids), len(g), flush=True)
            save(W / "blocks", out)


def block(vals):
    return bool(vals) and all(vals) and len(set(vals)) == 1


def cite():
    s = next(s for s in sites() if s["rank"] == 135)
    ref = decks()[s["id"]]
    rec = read(e.D / "snowrecon_us_lidar_pending_mt.json")["rows"][s["id"]]
    assert (
        set(ref["parcel"].split(" + ")) == set(s["lots"]) == set(rec["site"].split("+"))
    )
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    prior = {k: r for k, r in claims.items() if set(k.split("+")) <= set(s["lots"])}
    save(
        W / "cite",
        dict(
            **rec,
            coarse={
                k: ref[k]
                for k in [
                    "drop",
                    "return_15_25_m",
                    "floor_m",
                    "vert_above_snowline_m",
                    "pilot_capacity_days",
                ]
            },
            subset_claims=prior,
        ),
    )


def clusters():
    new = [s for s in sites() if len(s["lots"]) == 1]
    earlier = [
        r
        for lane in (55, 58)
        for r in pinned(lane, "sites").values()
        if len(r["lots"]) == 1
    ]
    rows = new + [
        s for s in earlier if s["lots"][0][:5] in {x["lots"][0][:5] for x in new}
    ]
    lots = [s["lots"][0] for s in rows]
    with patch.object(requests, "get", rb.checked):
        rec = {
            r["PARCELID"]: (g, n.ob.normalize(r["OwnerName"]))
            for r, g in n.w.raw(
                b.URL,
                ["PARCELID", "OwnerName"],
                "PARCELID IN (" + ",".join(map(repr, lots)) + ")",
            )
        }
    assert set(rec) == set(lots)
    links = []
    graph = {k: set() for k in lots}
    for a, c in itertools.combinations(rows, 2):
        if a not in new and a["lots"][0][:5] != c["lots"][0][:5]:
            continue
        i, j = a["lots"][0], c["lots"][0]
        p, u = rec[i]
        q, v = rec[j]
        if i[:5] != j[:5] and not p.intersects(q) and not block([u, v]):
            continue
        fn = n.w.projector(p.centroid.x)[0]
        link = b.contact(transform(fn, p), transform(fn, q))
        if link["connected"]:
            graph[i].add(j)
            graph[j].add(i)
        links.append(
            dict(
                ids=[a["id"], c["id"]],
                ranks=[a["rank"], c["rank"]],
                same_block=block([u, v]),
                **link,
            )
        )
    groups = {}
    for group in n.ob.groups(graph):
        if len(group) < 2 or not set(group).intersection(s["lots"][0] for s in new):
            continue
        groups[n.key(group)] = dict(
            fit=old.fit(sh.union_all([rec[i][0] for i in group])),
            same_block=block([rec[i][1] for i in group]),
        )
    save(W / "links", dict(links=links, connected=groups))


A = W / "r135"


def neighbours():
    rb.collect(
        dict(
            id="substitutes",
            lots=next(
                r["lots"]
                for r in read(W / "alternatives")["layouts"].values()
                if len(r["lots"]) == 5
            ),
        )
    )
    A.mkdir(exist_ok=True)
    save(A / "geo", read(W / "blocks")["r135-0"]["geo"])
    lands("r135")


def surfaces():
    with patch.object(b, "W", A):
        geo = b.geometry()
    surface = sma(sh.union_all(list(geo.values())))
    for k in geo:
        compare_sources(A, k, "r135/" + k + ".sources", surface)


def assemble():
    match = read(W / "match")["lots"]
    uid = "r135"
    with patch.object(b, "W", A):
        geo = b.polygons()
    assert all(not match[k]["inside"] and match[k]["match"] == "no_match" for k in geo)
    site = next(s for s in sites() if s["rank"] == 135)
    require_floor(read(W / "fits")[site["id"]])
    area = sh.union_all(list(geo.values()))
    require_floor(old.fit(area))
    jobs = read(W / "jobs")
    jobs[uid] = n.row(uid, area)
    save(W / "jobs", jobs)
    rb.disk()
    e.acquire(uid)
    for suffix in [".info", ".npy"]:
        if not (A / ("block" + suffix)).exists():
            os.link(W / (uid + suffix), A / ("block" + suffix))


def assembly_layouts():
    z, t = raster(A)
    a = read(W / "blocks")["r135-0"]
    layers = {i: read(A / (i + ".sources")) for i in a["geo"]}
    with patch.object(b, "W", A):
        geo = b.geometry()
    clipped, details = nw.private(A, geo, z, t)
    graph = {i: set() for i in geo}
    for i, j in itertools.combinations(geo, 2):
        if b.connection([i, j], geo)["connected"]:
            graph[i].add(j)
            graph[j].add(i)
    for i, p in clipped.items():
        _, q, _ = b.a.route.project(n.row(i, p))
        mask = b.a.geometry_mask([q.buffer(5)], z.shape, t, invert=True)
        vals = z[mask]
        details[i].update(
            missing=int(np.isnan(vals).sum()),
            required=len(vals),
            peak_bound_m=float(np.nanmax(vals)) if np.isfinite(vals).any() else None,
        )
        print(
            i,
            details[i]["missing"],
            details[i]["peak_bound_m"],
            details[i]["forest_m"],
            flush=True,
        )
    groups = {}
    for ids in n.ob.groups(graph, a["roots"]):
        key = n.key(ids)
        if any(not permitted(layers[i]) for i in ids):
            status = "boundary_review"
        elif any(details[i]["missing"] for i in ids):
            status = "pending_lidar"
        elif len(ids) > 3:
            status = "reserve"
        else:
            status = "evaluate"
        groups[key] = status
    save(
        W / "coverage",
        dict(
            grid=read(A / "block.info"), details=details, layers=layers, groups=groups
        ),
    )


def native():
    tiles = {}
    for win in read(A / "block.info")["windows"]:
        if "window" not in win:
            continue
        rb.disk()
        with requests.get(
            win["url"], headers={"Range": "bytes=0-510"}, stream=True, timeout=40
        ) as r:
            assert r.status_code == 206
            n.locked_reserve(511)
            header = r.raw.read(511)
            assert (
                b"LAYOUT=IFDS_BEFORE_DATA" in header
                and b"KNOWN_INCOMPATIBLE_EDITION=NO" in header
            )
            tiles[win["url"]] = "native USGS COG, no conversion"
    save(W / "native", tiles)


def flags():
    from statistics import median

    ids = read(W / "r135-0.ledger")
    data = query(
        b.URL + "/query",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,TotalValue,TotalBuildingValue,GISAcres,PropType",
        returnGeometry="false",
    )
    rows = {r["attributes"]["PARCELID"]: r["attributes"] for r in data["features"]}
    assert rows.keys() == ids.keys()
    values = {
        i: r["TotalValue"] / r["GISAcres"]
        for i, r in rows.items()
        if r["TotalValue"] and r["GISAcres"]
    }
    threshold = 3 * median(values.values())
    save(
        W / "flags",
        {
            i: dict(
                improved=(r["TotalBuildingValue"] or 0) > 0
                or r["PropType"] == "Improved Property",
                high_value=values[i] >= threshold if i in values else None,
            )
            for i, r in rows.items()
            if ids[i]["block"]
        },
    )


def best(rows):
    return min(
        (
            k
            for k, r in rows.items()
            if k != TRIM and r["assessment"] in ("pass", "steep terrain review")
        ),
        key=lambda k: (k.count("+"), -rows[k]["return_m"], k),
        default=None,
    )


def distances(t):
    return f"Distances in km · airstrip {t['strip']}, public airport {t['public']}, airline {t['airline']}, major {t['major']}, town {t['town']}, 50k city {t['city50k']}, 100k city {t['city100k']}."


def overview(a):
    rows = a["layouts"]
    v = rows[a["closest"]]
    trim = rows[TRIM]
    lines = [
        f"MT-O19 · no qualifying whole-lot alternative. Best return {v['return_m']} m, but only {v['vertical_m']} m above the R0 floor.",
        f"Closest layout · {a['closest']}. Return misses by {150-v['return_m']} m and snow-supported vertical by {150-v['vertical_m']} m. Two misses fail.",
        f"Survey comparison only · clipping {trim['removed_m2']} m² of PAD-US from {HIGH} retains {trim['return_m']} m return, {trim['vertical_m']} m vertical and {trim['days']} days. Requires survey and lot-line adjustment. Never a pass or claim. The original triple stays under boundary review.",
        "All eight whole-lot layouts share one recorded block. No forest-edge cell within 5 m. Deed limits, easements, legal and winter road access, owner type and sale status unknown.",
    ]
    for i, src in sorted(a["layers"].items()):
        lines.append(
            f"{i} · {'within limit' if permitted(src) else 'excluded'} · public depth in metres · PAD-US {src['pad']['depth_m']}, BLM SMA {src['sma']['depth_m']}, Montana {src['state']['depth_m']}."
        )
    for k, r in rows.items():
        exp = r["exposure"]["avalanche_exposure"]
        corner = r["corner"]
        note = (
            f"{corner['elevation_m']} m cell at {corner['distance_m']} m from forest"
            if corner
            else f"forest gap {r['forest_m']} m"
        )
        lines.append(
            f"{k} · {r['assessment']} · {r['return_m']} m return, {r['vertical_m']} m vertical, {r['days']:.4f} days. Base to road {r['base_road_gap_m']:.2f} m, {note}."
        )
        lines.append(
            f"Over 35° · {r['steep_pct']:.3f}%, longest section {r['steep_max_run_m']:.3f} m. Exposure above return {exp['area_m2']} m² up to {exp['steepest_deg']:.2f}°. Cat {'clear' if r['routes']['cat']['clear'] else 'not clear'}, descent {'clear' if r['routes']['return']['clear'] else 'not clear'}."
        )
        lines.append(distances(r["getting_there_km"]))
    return lines


def publish():
    OUT.mkdir(exist_ok=True)
    a = read(W / "alternatives")
    rows = a["layouts"]
    assert best(rows) is None and len(rows) == 9
    closest = min(
        (k for k in rows if k != TRIM),
        key=lambda k: (-rows[k]["return_m"], k.count("+"), k),
    )
    a.update(
        closest=closest,
        outcome="no_no_overlap_layout_clears",
        prior_commit=PIN,
        original_status="boundary_review",
        substitute_ledger=read(W / "substitutes.ledger"),
        flags=pinned(58, "alternate")["flags"],
    )
    save(OUT / "layouts.json", a)
    save(
        OUT / "handoff.json",
        dict(
            site="MT-O19",
            outcome=a["outcome"],
            closest_failed=closest,
            candidate=None,
            promote=False,
            original_status="boundary_review",
            trimmed_site=False,
            action="No replacement for due diligence. Survey hold remains.",
        ),
    )
    cards = {"MT-O19": overview(a)}
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=sites()))
    fits = read(W / "fits")
    cross = read(W / "links")
    assert all(x["fit"]["floor_m"] is None for x in cross["connected"].values())
    save(OUT / "cross.json", cross)
    access = read(e.ROOT / "docs/snowrecon_access.json")
    terrain = read(e.ROOT / "docs/snowrecon_terrain.json")
    index = decks()
    report = {}
    for s in sites():
        uid = s["id"]
        t = n.travel(access, uid)
        f = fits[uid]
        r = index.get(uid) or terrain[uid]
        ret = r["return_15_25_m"]
        relief = r["drop"] if uid in index else r["relief_m"]
        row = report[uid] = dict(
            **s,
            fit=f,
            getting_there_km=t,
            terrain_source=(
                "mt-assemblies-3/index.json"
                if s["rank"] == 135
                else (
                    "panhandle/index.json" if uid in index else "snowrecon_terrain.json"
                )
            ),
            return_m=ret,
            relief_m=relief,
            steep_max_run_m=r["steep_max_run_m"],
            vertical_m=None,
            days=None,
        )
        if f["floor_m"] is None:
            row.update(outcome="no_R0_floor")
            lines = cards[uid] = [
                f"R0 unverified · {f['n']} of 6 required stations, r² {f['r2']:.4f}. Floor, vertical and capacity unknown. No new lidar.",
                f"Existing terrain · {ret} m return ({ret-150:+} m against 150 m), {relief} m relief, longest steep section {r['steep_max_run_m']} m.",
            ]
            for link in cross["links"]:
                if uid in link["ids"] and not link["gap_m"]:
                    other = next(x for x in link["ids"] if x != uid)
                    lines.append(
                        other
                        + (
                            f" · same block, {link['shared_m']} m shared edge. Joint R0 check also lacks a floor."
                            if link["connected"]
                            else " · corner only, 0 m shared edge. Disconnected."
                        )
                    )
        else:
            assert s["rank"] == 135
            cov = read(W / "coverage")
            assert all(
                x["missing"] == x["required"] > 0 for x in cov["details"].values()
            )
            assert set(cov["groups"].values()) == {"pending_lidar", "boundary_review"}
            blockrow = read(W / "blocks")["r135-0"]
            blockrow.pop("geo")
            row.update(
                outcome="pending_lidar",
                reason="No usable cells in either native USGS window",
                prior=read(W / "cite"),
                block=blockrow,
                coverage=cov,
                screen=read(W / "match"),
                flags=read(W / "flags"),
                before=dict(
                    assembly="existing 10 m seven-lot assembly",
                    lidar="five-lot reference only, incomplete coverage",
                    neighbours="gap",
                    exposure="gap",
                ),
            )
            lines = cards[uid] = [
                f"Pending lidar · {f['n']} stations, R0 floor {f['floor_m']} m. Both USGS 1 m windows returned no usable cells over the block. Routes, exposure and forest high points unverified.",
                f"The published seven-lot assembly has {ret} m return on 10 m terrain. The five-lot lidar reference had incomplete coverage. Tested connected subsets of at most five lots only.",
                "One recorded block · 7 parents, 11 connected neighbours. No resort reference match. 30147828101010000 has improvements and high assessed value. Title, easements, winter access and sale status unknown.",
                "30137703101010000 · PAD-US depth 5.504118790118412 m. Layouts containing it require boundary review.",
            ]
        lines.append(distances(t))
    save(OUT / "sites.json", report)
    save(CARD, cards)
    save(
        OUT / "sources.json",
        dict(
            start_free=read(W / "start"),
            end_free=rb.disk(),
            df_free_bytes=list(map(int, (W / "disk").read_text().split())),
            bytes_reserved=read(W / "bytes"),
            limit=n.LIMIT,
            dnrc=b.URL,
            pad=b.PAD,
            state=b.STATE,
            sma=top.SMA,
            tiles={
                **{
                    w["url"]: pinned(55, "sources")["tiles"][w["url"]]
                    for w in a["grid"]["windows"]
                },
                **read(W / "native"),
            },
        ),
    )


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
