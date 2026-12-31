"""Montana follow-ups and R0-first triage. In-memory comparisons only."""

import json, sys, os
from unittest.mock import patch
from pathlib import Path
import requests
import numpy as np
import snowrecon_rank_mt53 as old
from snowrecon_rank_mt53 import rb, b, n, e, sh, transform, save, read
import snowrecon_rank_nw as nw
import snowrecon_top_leads as top

W = e.ROOT / ".west/r55"
OUT = e.D / "snowrecon_us_rank_mt55"
CARD = e.DOC / "rank-mt55.json"
PRIOR = read(old.OUT / "sites.json")
O = PRIOR["MT-O19"]
M = next(r for r in PRIOR.values() if r["rank"] == 41)
EDGE = "13187102201010000"
RANKS = (51, 55, 61, 67, 70, 72, 77, 78, 80, 81, 84, 85, 86, 88, 89)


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


def boundary():
    uid = O["id"]
    assert old.allowed(O, O["fit"], {})
    folder = W / uid
    folder.mkdir(exist_ok=True)
    if not (folder / "geo").exists():
        geo = rb.collect(O)
        assert set(geo) == set(O["details"])
        save(folder / "geo", geo)
    if not (folder / "state").exists():
        lands(uid)
    compare_sources(folder, EDGE, "boundary")


def extra():
    for lot, d in read(W / "heights")["lots"].items():
        if d["ceiling_m"] >= 145:
            compare_sources(W / "higher", lot, lot + ".sources")


def compare_sources(folder, lot, dest):
    g = sh.geometry.shape(read(folder / "geo")[lot])
    fn = n.w.projector(g.centroid.x)[0]
    p = transform(fn, g)
    layers = {
        k: sh.union_all([sh.geometry.shape(v["geometry"]) for v in read(folder / k)])
        for k in ("pad", "state")
    }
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
    layers["sma"] = sh.union_all(pieces)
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


def permitted(layers):
    return bool(layers) and all(
        v["depth_m"] <= 5 and v["width_m"] <= 5 for v in layers.values()
    )


def comparison_only(layers):
    return any(v["depth_m"] <= 5 and v["width_m"] <= 5 for v in layers.values())


def grid(uid, geo, f, preferred=None):
    if uid not in (O["id"], "higher", "MT-O211") or not old.allowed(
        O if uid != "MT-O211" else {"rank": 80}, f, {}
    ):
        raise ValueError("Outside qualified Montana grids")
    job = n.row(uid, sh.union_all(list(geo.values())))
    jobs = read(W / "jobs") if (W / "jobs").exists() else {}
    jobs[uid] = job
    save(W / "jobs", jobs)
    if preferred:
        save(W / (uid + ".json"), preferred)
    rb.disk()
    e.acquire(uid)
    for suffix in [".info", ".npy"]:
        target = W / uid / ("block" + suffix)
        if not target.exists():
            os.link(W / (uid + suffix), target)
    meta = read(W / (uid + ".info"))
    x, _, _, y = meta["bounds"]
    return (
        np.load(W / (uid + ".npy"), mmap_mode="r"),
        b.a.Affine(1, 0, x, 0, -1, y),
        meta,
    )


def four():
    uid = O["id"]
    assert comparison_only(read(W / "boundary"))
    with patch.object(b, "W", W / uid):
        geo = b.polygons()
    f = old.fit(sh.geometry.shape(read(W / uid / "geo")[O["lots"][0]]))
    assert f["floor_m"] == O["fit"]["floor_m"]
    key = n.key(geo)
    assert O["layouts"][key]["status"] == "reserve"
    urls = [x["url"] for x in O["grid"]["windows"] if "window" in x]
    z, t, meta = grid(uid, geo, f, urls)
    assert meta["sha256"] == O["grid"]["sha256"]
    area = sh.union_all(list(geo.values()))
    r = nw.measure(W / uid, key, area, z, t, n.roads(area, area.centroid.x))
    print(key, r["assessment"], r["return_m"], r["vertical_m"], r["days"])
    save(W / "four", dict(key=key, measurement=r, grid=meta))


def ring():
    for name, ids in [("triple", O["best"].split("+")), ("four", list(O["details"]))]:
        if not (W / (name + ".geo")).exists():
            save(W / (name + ".geo"), rb.collect(dict(id=name, lots=ids)))
    d = W / "higher"
    d.mkdir(exist_ok=True)
    save(d / "geo", read(W / "four.geo"))
    if not (d / "state").exists():
        lands("higher")
    with patch.object(b, "W", d):
        geo = b.polygons()
    f = old.fit(sh.union_all(list(geo.values())))
    assert f["floor_m"] == O["fit"]["floor_m"]
    z, t, meta = grid("higher", geo, f)
    print("higher", meta["missing"], flush=True)


def sites():
    return [s for s in read(W / "ranks")["sites"] if s["rank"] in RANKS]


def floors():
    geo = {
        r["properties"]["parcel"]: sh.geometry.shape(r["geometry"])
        for r in read(e.ROOT / "docs/mt_parcels.geojson")["features"]
    }
    nwgeo = {
        r["snowrecon_id"]: sh.geometry.shape(r["geometry"])
        for r in read(e.DOC / "panhandle/index.json")["rows"]
    }
    out = {}
    for s in sites():
        uid = s["id"]
        g = nwgeo[uid] if uid.startswith("NW") else geo[s["lots"][0]]
        f = out[uid] = old.fit(g)
        print(uid, f["n"], f["r2"], f["floor_m"], flush=True)
    save(W / "fits", out)


def cross():
    import itertools

    rows = [s for s in sites() if s["lots"][0].startswith(("07383", "07396", "56439"))]
    ids = [i for s in rows for i in s["lots"]]
    with patch.object(requests, "get", rb.checked):
        rec = {
            r["PARCELID"]: (p, n.ob.normalize(r["OwnerName"]))
            for r, p in n.w.raw(
                b.URL,
                ["PARCELID", "OwnerName"],
                "PARCELID IN (" + ",".join(map(repr, ids)) + ")",
            )
        }
    assert set(rec) == set(ids)
    out = []
    for a, c in itertools.combinations(rows, 2):
        if a["lots"][0][:5] != c["lots"][0][:5]:
            continue
        for i, j in itertools.product(a["lots"], c["lots"]):
            p, u = rec[i]
            q, v = rec[j]
            fn = n.w.projector(p.centroid.x)[0]
            contact = b.contact(transform(fn, p), transform(fn, q))
            out.append(
                dict(
                    ids=[a["id"], c["id"]],
                    lots=[i, j],
                    same_block=bool(u and u == v),
                    **contact,
                )
            )
            print(a["rank"], c["rank"], contact["gap_m"], bool(u and u == v))
    save(W / "cross", out)


def rank80():
    s = next(s for s in sites() if s["rank"] == 80)
    uid = s["id"]
    d = W / uid
    d.mkdir(exist_ok=True)
    fits = read(W / "fits")
    assert set(fits) == {r["id"] for r in sites()}
    assert [k for k, f in fits.items() if f["floor_m"] is not None] == [uid]
    if not (d / "geo").exists():
        save(d / "geo", rb.collect(s))
    if not (d / "state").exists():
        lands(uid)
    with patch.object(b, "W", d):
        geo = b.geometry()
        private = b.polygons()
    root = s["lots"][0]
    keys = [n.key(g) for g in ([root], list(geo))]
    assert len(geo) == 2 and b.connection(list(geo), geo)["connected"]
    nw.check_prior(keys)
    assert not set(keys) & read(n.OUT / "layouts.json").keys()
    z, t, meta = grid(uid, private, fits[uid])
    clipped, details = nw.private(d, geo, z, t)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    print("roads", roads is not None, meta["missing"], flush=True)
    rows = {}
    for k in keys:
        p = sh.union_all([clipped[i] for i in k.split("+")])
        f = old.fit(p)
        if f["floor_m"] is None:
            rows[k] = dict(status="no_R0_floor", fit=f)
            continue
        row = nw.measure(d, k, p, z, t, roads)
        row["depth_m"] = max(details[i]["depth_m"] for i in k.split("+"))
        rows[k] = row
        print(
            k,
            row.get("return_m"),
            row.get("assessment"),
            row.get("vertical_m"),
            flush=True,
        )
    save(
        W / "rank80",
        dict(
            layouts=rows, details=details, grid=meta, ledger=read(W / (uid + ".ledger"))
        ),
    )


def combined():
    byrank = {s["rank"]: s for s in sites()}
    out = []
    for ranks in [(55, 78, 88), (77, 89), (84, 86)]:
        ids = [byrank[k]["id"] for k in ranks]
        lots = [i for k in ranks for i in byrank[k]["lots"]]
        with patch.object(requests, "get", rb.checked):
            rec = {
                r["PARCELID"]: (g, n.ob.normalize(r["OwnerName"]))
                for r, g in n.w.raw(
                    b.URL,
                    ["PARCELID", "OwnerName"],
                    "PARCELID IN (" + ",".join(map(repr, lots)) + ")",
                )
            }
        assert (
            set(rec) == set(lots)
            and len({v[1] for v in rec.values()}) == 1
            and all(v[1] for v in rec.values())
        )
        geo = {k: p for k, (p, _) in rec.items()}
        graph = {
            i: {j for j in geo if i != j and b.connection([i, j], geo)["connected"]}
            for i in geo
        }
        groups = {}
        for group in n.ob.groups(graph):
            if len(group) < 2:
                continue
            f = old.fit(sh.union_all([geo[k] for k in group]))
            groups[n.key(group)] = f
            print(ranks, group, f["n"], f["floor_m"], flush=True)
        out.append(dict(ids=ids, ranks=ranks, lots=lots, connected_fits=groups))
    save(W / "combined", out)


def county():
    from snowrecon_rank_mt53_screen import SUB, BASE, SEARCH

    zoning = query(
        SEARCH, q='orgid:xh3dsZbIkSAmWWRV (zoning OR "zoning district")', num=100
    )
    layers = query(BASE + "PublicMap/FeatureServer")["layers"]
    out = {}
    with patch.object(requests, "get", rb.checked):
        for row, p in n.w.raw(
            b.URL, ["PARCELID"], "PARCELID IN (" + ",".join(map(repr, M["lots"])) + ")"
        ):
            fn = n.w.projector(p.centroid.x)[0]
            subs = list(n.w.raw(SUB, ["FID"], box=p.bounds))
            out[row["PARCELID"]] = [
                transform(fn, p).intersection(transform(fn, g)).area
                for _, g in subs
                if p.intersects(g)
            ]
    assert set(out) == set(M["lots"])
    save(
        W / "county",
        dict(
            zoning_search=SEARCH,
            zoning_results=[r["id"] for r in zoning["results"]],
            public_map=BASE + "PublicMap/FeatureServer",
            public_layers=[r["name"] for r in layers],
            subdivision=SUB,
            intersections_m2=out,
        ),
    )


def heights():
    d = W / "higher"
    meta = read(d / "block.info")
    assert meta["missing"] == 0
    x, _, _, y = meta["bounds"]
    z = np.load(d / "block.npy", mmap_mode="r")
    t = b.a.Affine(1, 0, x, 0, -1, y)
    with patch.object(b, "W", d):
        geo = b.geometry()
    clipped, info = nw.private(d, geo, z, t)
    for k, p in clipped.items():
        _, proj, inv = b.a.route.project(n.row(k, p))
        mask = b.a.geometry_mask([proj], z.shape, t, invert=True)
        peak = float(z[mask].max())
        info[k]["peak_m"] = peak
        info[k]["ceiling_m"] = peak - O["fit"]["floor_m"]
        print(k, info[k]["ceiling_m"], info[k]["depth_m"], flush=True)
    graph = {
        i: {j for j in geo if i != j and b.connection([i, j], geo)["connected"]}
        for i in geo
    }
    groups = {}
    for group in n.ob.groups(graph, O["lots"]):
        k = n.key(group)
        if k in O["layouts"]:
            continue
        groups[k] = max(info[i]["ceiling_m"] for i in group)
    print(len(groups), sum(h >= 145 for h in groups.values()))
    save(W / "heights", dict(lots=info, groups=groups, grid=meta))


def expanded_keys(h):
    trio = set(O["best"].split("+"))
    return [
        k
        for k, v in h["groups"].items()
        if v >= 145
        and (k.count("+") <= 2 or (k.count("+") == 3 and trio <= set(k.split("+"))))
    ]


def extensions():
    h = read(W / "heights")
    d = W / "higher"
    meta = h["grid"]
    assert old.allowed(O, O["fit"], {}) and meta["missing"] == 0
    x, _, _, y = meta["bounds"]
    z = np.load(d / "block.npy", mmap_mode="r")
    t = b.a.Affine(1, 0, x, 0, -1, y)
    with patch.object(b, "W", d):
        geo = b.polygons()
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    keys = expanded_keys(h)
    nw.check_prior(keys)
    assert not set(keys) & (read(n.OUT / "layouts.json").keys() | O["layouts"].keys())
    for key in sorted(keys, key=len):
        target = d / (key + ".result")
        if target.exists():
            continue
        parts = key.split("+")
        if any(
            not comparison_only(read(W / (lot + ".sources")))
            for lot in parts
            if h["lots"][lot]["ceiling_m"] >= 145
        ):
            save(target, dict(status="boundary_review"))
            continue
        p = sh.union_all([geo[i] for i in parts])
        f = old.fit(p)
        if not old.allowed(O, f, {}):
            save(target, dict(status="no_R0_floor", fit=f))
            continue
        rb.disk()
        # Crop to a 60 m halo on the common 3 m alignment.
        _, poly, _ = b.a.route.project(n.row(key, p))
        l, bot, r, top_y = poly.buffer(60).bounds
        i = max(0, int((y - top_y) // 3) * 3)
        j = max(0, int((l - x) // 3) * 3)
        sub = z[i : int(np.ceil((y - bot) / 3)) * 3, j : int(np.ceil((r - x) / 3)) * 3]
        row = nw.measure(d, key, p, sub, t * b.a.Affine.translation(j, i), roads)
        print(
            key,
            row.get("assessment"),
            row.get("return_m"),
            row.get("vertical_m"),
            row.get("days"),
            flush=True,
        )
        save(target, row)


def context():
    from statistics import median
    from snowrecon_rule10_us34 import classify

    h = read(W / "heights")
    keys = expanded_keys(h)
    best = select({k: read(W / "higher" / (k + ".result")) for k in keys})
    assert best
    if not (W / "selected.ledger").exists():
        rb.collect(dict(id="selected", lots=best.split("+")))
    flags = {}
    jobs = []
    for folder, keys2, ledger in [
        ("higher", keys + [read(W / "four")["key"]], "four"),
        ("MT-O211", list(read(W / "rank80")["layouts"]), "MT-O211"),
    ]:
        with patch.object(b, "W", W / folder):
            geo = b.polygons()
        for key in keys2:
            jobs.append(
                [
                    key,
                    None,
                    None,
                    sh.geometry.mapping(sh.union_all([geo[i] for i in key.split("+")])),
                ]
            )
        ids = set(read(W / (ledger + ".ledger")))
        if folder == "higher":
            ids.update(read(W / "selected.ledger"))
        ids.discard("99999999999999999")
        rec = query(
            b.URL + "/query",
            where="PARCELID IN (" + ",".join(map(repr, sorted(ids))) + ")",
            outFields="PARCELID,OwnerName,TotalValue,TotalBuildingValue,GISAcres,PropType",
            returnGeometry="false",
        )
        attrs = [x["attributes"] for x in rec["features"]]
        assert {r["PARCELID"] for r in attrs} == ids
        values = {
            r["PARCELID"]: r["TotalValue"] / r["GISAcres"]
            for r in attrs
            if r["TotalValue"] and r["GISAcres"]
        }
        medianvalue = median(values.values())
        for r in attrs:
            k = r["PARCELID"]
            if k not in geo:
                continue
            rel = values[k] / medianvalue if k in values else None
            flags[k] = dict(
                classification=classify(r["OwnerName"] or ""),
                improved=bool(
                    (r["TotalBuildingValue"] or 0) > 0
                    or r["PropType"] == "Improved Property"
                ),
                density_ratio=rel,
                high_value=rel >= 3 if rel is not None else None,
            )
        if folder == "higher":
            row = read(W / "higher" / (best + ".result"))
            base = sh.Point(row["routes"]["return"]["line"]["polyline"][-1])
            roads = n.roads(sh.union_all(list(geo.values())), base.x)
            gap = transform(n.w.projector(base.x)[0], base).distance(roads)
    travel = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    save(
        W / "context",
        dict(
            best=best,
            base_road_gap_m=gap,
            flags=flags,
            travel={k: n.travel(travel, k) for k, *_ in jobs},
        ),
    )
    print(best, gap, flush=True)


def road():
    from rasterio.warp import reproject, Resampling

    d = W / "higher"
    meta = read(d / "block.info")
    x, _, _, y = meta["bounds"]
    z = np.load(d / "block.npy", mmap_mode="r")
    t = b.a.Affine(1, 0, x, 0, -1, y)
    k = read(W / "context")["best"]
    with patch.object(b, "W", d):
        geo = b.polygons()
    p = sh.union_all([geo[i] for i in k.split("+")])
    fwd = n.w.projector(p.centroid.x)[0]
    a = b.a
    epsg, poly, inv = a.route.project(n.row(k, p))
    l, bot, r, top_y = poly.buffer(60).bounds
    i = max(0, int((y - top_y) // 3) * 3)
    j = max(0, int((l - x) // 3) * 3)
    sub = z[i : int(np.ceil((y - bot) / 3)) * 3, j : int(np.ceil((r - x) / 3)) * 3]
    t = t * a.Affine.translation(j, i)
    t3 = t * a.Affine.scale(3)
    small = np.empty((sub.shape[0] // 3, sub.shape[1] // 3), dtype="float32")
    reproject(
        sub,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    z = small.astype(float)
    mask = a.geometry_mask([poly], z.shape, t3, invert=True)
    row = read(d / (k + ".result"))
    ll = row["routes"]["return"]["line"]["polyline"][-1]
    col, rr = ~t3 * fwd(*ll)
    base = int(rr) * z.shape[1] + int(col)
    assert mask.flat[base]
    u, v, length, grade = a.route.links(z, mask, poly, t3)
    ok = np.abs(grade) <= 25
    graph = a.route.csr_matrix((length[ok], (u[ok], v[ok])), shape=(z.size, z.size))
    dist, parents = a.route.dijkstra(
        graph, indices=base, directed=False, return_predecessors=True
    )
    result = n.road_link(
        n.roads(p, p.centroid.x), {}, poly, t3, z, mask, base, dist, parents, inv
    )
    save(W / "road", result)
    print(result)


def headers():
    out = {}
    for uid in [O["id"], "higher", "MT-O211"]:
        for v in read(W / (uid + ".info"))["windows"]:
            url = v["url"]
            if "window" not in v or url in out:
                continue
            rb.disk()
            with requests.get(
                url, headers={"Range": "bytes=0-510"}, stream=True, timeout=40
            ) as r:
                assert r.status_code == 206
                n.locked_reserve(511)
                data = r.raw.read(511)
                assert (
                    b"LAYOUT=IFDS_BEFORE_DATA" in data
                    and b"KNOWN_INCOMPATIBLE_EDITION=NO" in data
                )
                out[url] = "original COG, no conversion"
    save(W / "headers", out)


BLOCK = "not a lead: resort or club land"


def disposition(row):
    return (
        BLOCK
        if row["inside"]
        or row["match"] in ("match (exact name)", "match (mailing address)")
        else "unresolved"
    )


def select(rows):
    ok = [
        k
        for k, r in rows.items()
        if r.get("assessment") in ("pass", "steep terrain review")
        and r["return_m"] >= 145.26
        and r["vertical_m"] >= 150
        and all(r["routes"][t]["clear"] for t in ("cat", "return"))
    ]
    return min(ok, key=lambda k: (k.count("+"), -rows[k]["return_m"], k), default=None)


def mark_boundaries(h):
    disputed = {i for i, layers in h["overlaps"].items() if not permitted(layers)}

    def mark(key, row):
        if disputed.intersection(key.split("+")):
            row.update(
                terrain_assessment=row["assessment"],
                terrain_status=row["status"],
                assessment="boundary_review",
                status="boundary_review",
                comparison_only=True,
            )

    for key, row in h["measured"].items():
        mark(key, row)
    mark(h["four"]["key"], h["four"]["measurement"])
    for key, row in h["groups"].items():
        if disputed.intersection(key.split("+")):
            row["status"] = "boundary_review"
    h["outcome"] = "boundary_review"
    h["eligible_best"] = select(h["measured"])
    assert h["eligible_best"] is None


def comparison_lines(h):
    ctx = h["context"]
    best = ctx["best"]
    measured = h["measured"]
    t = ctx["travel"][best]
    v = measured[best]
    fourth = h["four"]["measurement"]
    lines = [
        f"Boundary review · PAD-US depth {h['overlaps']['13187115101010000']['pad']['depth_m']} m exceeds 5 m. Survey required. USGS 1 m terrain comparison only · steep terrain review. Alternative triple · {best}.",
        f"{v['return_m']} m return, {v['vertical_m']} m above the {v['fit']['floor_m']} m R0 floor and {v['days']:.3f} days. Comparison only, no published pass.",
        f"{v['steep_pct']:.3f}% over 35°. Longest steep section {v['steep_max_run_m']:.3f} m. Cat and return avoid sustained steep cells. {v['exposure']['avalanche_exposure']['area_m2']} m² of exposure above the return.",
        f"Base to mapped road · {ctx['base_road_gap_m']:.2f} m straight line, {h['road']['distance_m']:.2f} m on the terrain link. Legal and winter access unknown.",
        f"Boundary review · original triple plus {EDGE} · {fourth['return_m']} m return and {fourth['vertical_m']} m above floor. Two misses still fail.",
    ]
    for i, src in h["overlaps"].items():
        lines.append(
            i
            + " · public overlap depth / width in metres · "
            + ", ".join(
                f"{label} {src[k]['depth_m']} / {src[k]['width_m']}"
                for k, label in [
                    ("pad", "PAD-US"),
                    ("sma", "BLM SMA"),
                    ("state", "Montana"),
                ]
            )
            + "."
        )
    for k, r in measured.items():
        if k != best:
            lines.append(
                k
                + f" · boundary review · terrain only: {r['terrain_assessment']} · {r['return_m']} m return, {r['vertical_m']} m above floor, {r['days']:.3f} days."
            )
    lines.extend(
        [
            f"Triple distances in km · airstrip {t['strip']}, public airport {t['public']}, airline {t['airline']}, major {t['major']}, town {t['town']}, 50k city {t['city50k']}, 100k city {t['city100k']}.",
            "Same recorded block. No resort reference match. Owner type, deed and exchange limits, easements and sale status unknown. Verify boundaries before relying on the layout.",
        ]
    )
    return lines


def publish():
    OUT.mkdir(exist_ok=True)
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=sites()))
    hits = read(W / "match")
    hits.update(
        county=read(W / "county"),
        osm=read(e.DOC / "sweetgrass-rule10/review.json")["osm"]["sha256"],
        flags=M["flags"],
        prior="#479",
        outcome=BLOCK,
        measured=False,
    )
    matched = [i for i in M["lots"] if disposition(hits["lots"][i]) == BLOCK]
    assert matched == ["25042620101010000"]
    save(OUT / "madison.json", hits)
    h = read(W / "heights")
    ctx = read(W / "context")
    keys = expanded_keys(h)
    measured = {k: read(W / "higher" / (k + ".result")) for k in keys}
    best = select(measured)
    assert best == ctx["best"]
    for k in best.split("+"):
        assert hits["lots"][k]["match"] == "no_match" and not hits["lots"][k]["inside"]
    higher = {
        i: read(W / (i + ".sources"))
        for i, r in h["lots"].items()
        if r["ceiling_m"] >= 145
    }
    h["groups"] = {
        k: dict(
            ceiling_m=v,
            reason=(
                "measured"
                if k in measured
                else (
                    "below 145 m even at peak"
                    if v < 145
                    else "reserve · smaller triple clears terrain"
                )
            ),
        )
        for k, v in h["groups"].items()
    }
    h.update(
        context=ctx,
        road=read(W / "road"),
        measured=measured,
        overlaps={EDGE: read(W / "boundary"), **higher},
        four=read(W / "four"),
        contacts={k: read(W / (k + ".ledger")) for k in ["triple", "four", "selected"]},
        prior="#479 data/snowrecon_us_rank_mt53/sites.json",
        prior_layouts=list(O["layouts"]),
        outcome="steep terrain review",
    )
    mark_boundaries(h)
    save(OUT / "higher.json", h)
    t = ctx["travel"][best]
    lines = comparison_lines(h)
    cards = {
        O["id"]: lines,
        M["id"]: [
            "Not a lead: resort or club land. Lot 25042620101010000 matches a complete cadastral mailing address in the resort reference set, including any unit.",
            "No mapped resort intersection. This is an affiliation screen, not proof of ownership. The association and improvement flags did not decide it. No lidar measurement.",
            "The other two blocks returned one non-match and one incomplete record. County land-use zoning remains unverified.",
        ],
    }
    terrain = read(e.ROOT / "docs/snowrecon_terrain.json")
    nwrows = {
        r["snowrecon_id"]: r for r in read(e.DOC / "panhandle/index.json")["rows"]
    }
    access = read(e.ROOT / "docs/snowrecon_access.json")
    cross = read(W / "cross")
    joined = read(W / "combined")
    report = {}
    for s in sites():
        uid = s["id"]
        f = read(W / "fits")[uid]
        row = report[uid] = dict(**s, fit=f, getting_there_km=n.travel(access, uid))
        if f["floor_m"] is None:
            if uid in nwrows:
                d = nwrows[uid]
                drop = d["drop"]
                source = "panhandle/index.json"
            else:
                d = terrain[uid]
                drop = d["relief_m"]
                source = "snowrecon_terrain.json"
            ret = d["return_15_25_m"]
            row.update(
                outcome="no_R0_floor",
                terrain_source=source,
                return_m=ret,
                margin_m=ret - 150,
                relief_m=drop,
                steep_max_run_m=d["steep_max_run_m"],
                vertical_m=None,
                days=None,
            )
            cards[uid] = [
                f"R0 unverified · {f['n']} stations, r² {f['r2']:.4f}. No new lidar. Snow-supported vertical and capacity unknown.",
                f"Existing terrain context · {ret} m return ({ret-150:+} m against 150 m), {drop} m relief and {d['steep_max_run_m']} m longest steep section.",
            ]
            for link in cross:
                if uid not in link["ids"]:
                    continue
                other = next(i for i in link["ids"] if i != uid)
                note = (
                    f"{link['shared_m']} m shared edge. Combined site also lacks an R0 floor."
                    if link["connected"]
                    else (
                        f"{link['gap_m']} m gap. No bridge."
                        if link["gap_m"]
                        else "Corner only · 0 m shared edge. Disconnected."
                    )
                )
                cards[uid].append(f"Same block as {other} · {note}")
        else:
            assert s["rank"] == 80
            r = read(W / "rank80")
            row.update(
                **r,
                before=dict(
                    contacts="gap",
                    layouts="gap",
                    forest="gap",
                    lidar="gap",
                    exposure="gap",
                    terrain="done docs/snowrecon_terrain.json",
                ),
                outcome="no_better_layout",
            )
            cards[uid] = [
                f"USGS 1 m · fail. R0 floor {f['floor_m']} m. Neither layout clears return, vertical or capacity."
            ]
            for k, a in r["layouts"].items():
                cards[uid].append(
                    old.terrain_line(k, a) + f" Return misses by {-a['margin_m']} m."
                )
            for lot, d in r["details"].items():
                cards[uid].append(
                    f"{lot} · forest-edge cell {d['high']['elevation_m']} m at {d['high']['distance_m']} m from forest. Public overlap depth {d['depth_m']} m."
                )
    save(OUT / "sites.json", report)
    save(OUT / "cross.json", dict(links=cross, groups=joined))
    save(
        OUT / "handoff.json",
        dict(
            site=O["id"],
            best=best,
            added_lots=sorted(set(best.split("+")) - set(O["lots"])),
            getting_there_km=t,
            road=h["road"],
            manual=[
                "Verify boundary with conflicting overlays",
                "Review terrain exposure and route",
                "Verify title, land exchange, easement, winter access, sale and resort affiliation",
            ],
            status="boundary_review",
            comparison_only=True,
            promote=False,
            madison=BLOCK,
        ),
    )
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
            tiles=read(W / "headers"),
        ),
    )
    save(CARD, cards)


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
