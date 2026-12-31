"""Read-only v20.53 Utah identity, Montana boundary and Idaho gap audit."""

import subprocess
from unittest.mock import patch

import snowrecon_handoff_dd as dd
import snowrecon_rank_w_mt_ut as prev
from snowrecon_rank_w_mt_ut import W, mt, n, read, save, sh, transform

OUT = n.ROOT / "docs/snowrecon_us/ut-verify"
UT = [v for v in prev.R if v["tab"] in ("utah", "plateaus")]


def disk_sample():
    n.guard()
    with (W / "disk").open("ab") as log:
        subprocess.run(["df", "-k", "."], stdout=log, check=True)


def get(url, **params):
    disk_sample()
    r = mt.metered(url, params=params, timeout=40)
    r.raise_for_status()
    return r


def verify():
    for row in UT:
        k = row["id"]
        ids = read(prev.OUT / (k + ".json"))["best"].split("+")
        county = k.split("-")[1].title()
        url = n.w.URLS["UT-" + county]
        with patch.object(n.w, "request", clean_request):
            features = list(
                n.w.raw(
                    url,
                    ["PARCEL_ID", "OWN_TYPE"],
                    "PARCEL_ID IN ('" + "','".join(ids) + "')",
                )
            )
        save(
            W / (county + ".geo"),
            [{**f, "geom": sh.geometry.mapping(p)} for f, p in features],
        )
        print(county, len(features))
        if county == "Weber":
            with patch.object(
                dd, "public", lambda url, **params: get(url, **params).content
            ):
                vals = dd.identities(county, ids)
            save(W / "weber", blocks(ids, vals))


def blocks(ids, vals):
    labels = []
    result = {}
    for i in ids:
        name = n.ob.normalize(vals.get(i))
        if name and name not in labels:
            labels.append(name)
        result[i] = {
            "block": labels.index(name) + 1 if name else None,
            "kind": dd.classify(name.upper()) if name else "unverified",
        }
    return result


def boundary():
    key = "04232405101010000"
    with patch.object(n.w, "request", clean_request):
        [(v, g)] = list(
            n.w.raw(n.ob.co.DNRC, ["PARCELID", "PropType"], f"PARCELID='{key}'")
        )
    assert v["PARCELID"] == key
    save(W / "base", sh.geometry.mapping(g))
    box = g.buffer(0.0002).bounds
    params = {
        "f": "geojson",
        "geometry": ",".join(map(str, box)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "where": "1=1",
    }
    with patch.object(n.w, "request", clean_request):
        save(
            W / "dnrc",
            [
                sh.geometry.mapping(p)
                for v, p in n.w.raw(n.ob.co.DNRC, ["PARCELID", "PropType"], box=box)
                if v["PropType"] == "Exempt Property"
            ],
        )
    params["geometryPrecision"] = 9
    data = get(n.ob.mt.MT + "2/query", outFields="OBJECTID", **params).json()
    assert not data.get("exceededTransferLimit")
    save(W / "state", data["features"])


ID = read(OUT / "rank.json")["sites"]


def county(r):
    return {
        36: "ID-Clearwater",
        39: "ID-Shoshone",
        40: "ID",
        42: "ID-Clearwater",
        46: "ID",
    }[r["rank"]]


def clean_request(url, **kw):
    data = get(url + "/query", **kw).json()
    if data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("incomplete")
    return data


def adjoining(r):
    k = r["id"]
    c = county(r)
    field = n.w.KEYS[c]
    ids = r["lots"]
    with patch.object(n.w, "request", clean_request):
        rows = list(n.w.lot_rows(c, field + " IN ('" + "','".join(ids) + "')"))
        roots = {i: p for i, p, _, _ in rows}
        assert sorted(roots) == sorted(ids) and len(rows) == len(ids)
        area = sh.union_all(list(roots.values()))
        ledger = {}
        labels = []
        for i, p, name, attrs in n.w.lot_rows(c, box=area.buffer(0.0001).bounds):
            if not p.intersects(area):
                continue
            if i in ledger:
                raise ValueError("duplicate ID")
            if name and name not in labels:
                labels.append(name)
            kind = (
                dd.classify(" ".join(x for x in name if x).upper())
                if name
                else "unverified"
            )
            if attrs.get("PUBLIC_STD"):
                kind = "government"
            ledger[i] = {
                "block": labels.index(name) + 1 if name else None,
                "kind": kind,
                "geometry": sh.geometry.mapping(p),
            }
        assert set(ids) <= ledger.keys()
        save(W / k, ledger)
        print(
            k,
            len(ledger),
            [
                (i, v["block"], v["kind"])
                for i, v in ledger.items()
                if i in ids or v["block"] in {ledger[j]["block"] for j in ids}
            ],
            flush=True,
        )


IDL = "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/Idaho_Surface_Management_Agency/FeatureServer/6"


def layer(k, url, field, area):
    box = area.envelope.buffer(0.0003)
    params = {
        "f": "json",
        "geometry": ",".join(map(str, box.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "where": "1=1",
        "returnGeometry": "false",
        "outFields": "OBJECTID," + field,
    }
    data = get(url + "/query", **params).json()
    assert not data.get("exceededTransferLimit")
    ids = {
        f["attributes"]["OBJECTID"]: f["attributes"][field] for f in data["features"]
    }
    print(k, len(ids), mt.Counter(ids.values()), flush=True)
    save(W / (k + ".ids"), ids)
    for oid, kind in ids.items():
        path = W / (field + str(oid))
        if path.exists():
            continue
        if kind in ("PVT", "Private", "P", "PRIVATE") and field == "MGMT_AGNCY":
            continue
        d = get(
            url + "/query",
            f="geojson",
            objectIds=oid,
            returnGeometry="true",
            outFields=field,
            outSR=4326,
        ).json()
        assert len(d["features"]) == 1
        save(path, d["features"][0]["geometry"])


def overlay(k):
    if k == "MT":
        layer(k, dd.top.SMA, "ADMIN_AGENCY_CODE", sh.geometry.shape(read(W / "base")))
        return
    data = read(W / k)
    roots = next(r for r in ID if r["id"] == k)["lots"]
    blocks = {data[i]["block"] for i in roots}
    area = sh.union_all(
        [
            sh.geometry.shape(v["geometry"])
            for v in data.values()
            if v["block"] in blocks
        ]
    )
    layer(k, IDL, "MGMT_AGNCY", area)


def stats(p, public):
    cut = p.intersection(public)
    v = n.ob.overlap(p, cut)
    return {
        "area_m2": cut.area,
        "depth_m": v["max_depth_m"] if v else 0,
        "bounds_5070": list(cut.bounds) if cut.area else None,
        "status": v["status"] if v else "clear",
    }


def mt_check():
    g = sh.geometry.shape(read(W / "base"))
    p = transform(mt.edge.xy, g)
    mt.ce.mt.W = W
    mt.ce.mt.configure()
    trees = mt.edge.layers("mt")
    pad = mt.edge.clip(trees[0], p.envelope.buffer(100))
    state = sh.union_all(
        [
            transform(mt.edge.xy, sh.geometry.shape(f["geometry"]))
            for f in read(W / "state")
        ]
    )
    sma = sh.union_all(
        [
            transform(
                mt.edge.xy,
                sh.clip_by_rect(
                    sh.geometry.shape(read(W / ("ADMIN_AGENCY_CODE" + i))),
                    *g.buffer(0.003).bounds,
                ),
            )
            for i, v in read(W / "MT.ids").items()
            if v == "USFS"
        ]
    )
    return {
        k: stats(p, v)
        for k, v in [
            (
                "DNRC exempt neighbours",
                sh.union_all(
                    [
                        transform(mt.edge.xy, sh.geometry.shape(v))
                        for v in read(W / "dnrc")
                    ]
                ),
            ),
            ("PAD-US", pad),
            ("BLM SMA", sma),
            ("Montana cadastral public", state),
            ("PAD and Montana union", sh.union_all([pad, state])),
        ]
    }


def fit(r):
    k = r["id"]
    data = read(W / k)
    point = sh.union_all(
        [sh.geometry.shape(data[i]["geometry"]) for i in r["lots"]]
    ).centroid
    with patch.object(
        mt.requests.sessions.Session,
        "request",
        side_effect=RuntimeError("offline only"),
    ):
        v = prev.us.floor(point.y, point.x)
    return dict(v, lon=point.x, lat=point.y)


def qualified(v):
    return (
        v["floor_m"] is not None
        and v["n"] >= 6
        and v["r2"] >= 0.4
        and all(
            s["ghcn_id"].startswith("USS") and s["id"].endswith(":SNTL")
            for s in v["stations"]
        )
    )


def old():
    import gzip
    import json

    out = {}
    for file in [
        "owner-blocks/west/id/ledger.json.gz",
        "fs-edge/id.ledger.json.gz",
        "fs-edge/id-counties/ledger.json.gz",
    ]:
        with gzip.open(prev.e.DOC / file) as f:
            data = json.load(f)
        for d in data if isinstance(data, list) else [data]:
            for v in d["layouts"]:
                key = n.key([x.split(":")[-1] for x in v["lots"]])
                out.setdefault(
                    key,
                    {
                        "source": file,
                        "ref": v.get("snowrecon_id")
                        or (v.get("result") or {}).get("snowrecon_id"),
                    },
                )
    for key, v in read(n.CLAIMS).items():
        out[key] = {"source": v["source"], "ref": v["id"], "status": v["status"]}
    return out


def plan(r, trees, cites):
    k = r["id"]
    d = read(W / k)
    ids = r["lots"]
    fitdata = fit(r)
    save(W / (k + ".fit"), fitdata)
    assert qualified(fitdata)
    geo = {
        i: transform(mt.edge.xy, sh.geometry.shape(x["geometry"])) for i, x in d.items()
    }
    extent = sh.union_all(list(geo.values())).envelope.buffer(50)
    fee, nf, tribe = trees
    public = mt.edge.clip(fee, extent)
    forest = mt.edge.clip(nf, extent)
    idl = {}
    for oid, v in read(W / (k + ".ids")).items():
        if v == "PRIVATE":
            continue
        g = sh.geometry.shape(read(W / ("MGMT_AGNCY" + oid)))
        idl[oid] = transform(
            mt.edge.xy,
            sh.clip_by_rect(g, *transform(mt.edge.ll, extent.buffer(300)).bounds),
        )
    idland = sh.union_all(list(idl.values()))
    forest = sh.union_all(
        [forest] + [p for i, p in idl.items() if read(W / (k + ".ids"))[i] == "USFS"]
    )
    lots = {}
    for i, p in geo.items():
        row = d[i]
        del row["geometry"]
        row["contacts"] = {
            j: prev.contact(p, geo[j]) for j in ids if i != j and p.intersects(geo[j])
        }
        row["pad"] = stats(p, public)
        row["idl"] = stats(p, idland)
        if not row["block"] or row["block"] not in {d[j]["block"] for j in ids}:
            reason = "different or unverified record"
        elif row["kind"] in ("government", "tribal_or_native_corporation") or len(
            tribe.query(p, predicate="intersects")
        ):
            reason = "public or tribal"
        elif "boundary_review" in [row["pad"]["status"], row["idl"]["status"]]:
            reason = "boundary review"
        else:
            reason = "parent" if i in ids else "same record"
            lots[i] = mt.edge.polygon(p.difference(public).difference(idland))
        row["reason"] = reason
    graph = {
        i: {
            j
            for j in lots
            if j != i
            and d[i]["block"] == d[j]["block"]
            and prev.contact(p, lots[j])["connected"]
        }
        for i, p in lots.items()
    }
    groups = sorted(n.ob.groups(graph, set(ids) & set(lots)), key=lambda t: (len(t), t))
    layouts = {
        n.key(t): {
            "connected": sh.union_all([lots[i] for i in t]).geom_type == "Polygon"
        }
        for t in groups
    }
    plans = {
        "contacts": d,
        "layouts": layouts,
        "cites": {key: cites[key] for key in layouts if key in cites},
    }
    save(W / (k + ".plan"), plans)
    save(
        W / (k + ".geom"),
        {"nf": forest.wkb_hex, "lots": {i: p.wkb_hex for i, p in lots.items()}},
    )
    print(
        r["rank"],
        len(layouts),
        len(plans["cites"]),
        [
            (i, v["reason"])
            for i, v in d.items()
            if v["reason"] != "different or unverified record"
        ],
        flush=True,
    )


def setup():
    prev.configure()
    for r in ID[:-1]:
        k = r["id"]
        prev.scope[k] = r
        mt.rows[k] = dict(r, floor_m=read(W / (k + ".fit"))["floor_m"])


def metadata(k):
    assert qualified(read(W / (k + ".fit")))
    disk_sample()
    prev.a.metadata(mt.job_for(k, list(mt.geometry(k)[0])))
    print(k, len(read(W / (k + ".json"))), flush=True)


def tile(item):
    k, index, url = item
    folder = W / (k + str(index))
    folder.mkdir(exist_ok=True)
    if not (folder / "bytes").exists():
        (folder / "bytes").symlink_to(W / "bytes")
    if (folder / (k + ".dem")).exists():
        return
    save(folder / (k + ".json"), [url])
    disk_sample()
    with patch.object(prev, "W", folder):
        prev.mosaic(k)


def tiles(rows):
    from concurrent.futures import ProcessPoolExecutor

    import numpy as np

    jobs = {}
    for r in rows:
        k = r["id"]
        assert qualified(read(W / (k + ".fit")))
        jobs[k] = sorted(
            read(W / (k + ".json")), key=lambda url: ("one_meter" in url, url)
        )
    with ProcessPoolExecutor(5) as pool:
        list(
            pool.map(
                tile,
                [(k, i, u) for k, urls in jobs.items() for i, u in enumerate(urls)],
            )
        )
    for k, urls in jobs.items():
        if not urls:
            continue
        windows = []
        for step in [1, 3]:
            z = None
            for i, url in enumerate(urls):
                folder = W / (k + str(i))
                info = read(folder / (k + ".dem"))
                layer = np.load(folder / (k + f".grid{step}.npy"), mmap_mode="r")
                if z is None:
                    z = np.full(layer.shape, np.nan, "float32")
                    bounds = info["bounds"]
                assert info["bounds"] == bounds and info["windows"][0]["url"] == url
                if step == 1:
                    windows.append(info["windows"][0])
                add = np.isnan(z) & np.isfinite(layer)
                windows[i][f"added_{step}m"] = int(add.sum())
                np.copyto(z, layer, where=add)
            np.save(W / (k + f".grid{step}"), z)
        save(W / (k + ".dem"), dict(info, windows=windows))


def needs_measurement(before, after):
    return not before.equals(after)


def duplicates(features):
    pieces = []
    pairs = []
    keep = []
    for index, (pid, g) in enumerate(features):
        duplicate = None
        for j, (other, q) in enumerate(features[:index]):
            equal = g.equals(q)
            if equal and duplicate is None:
                duplicate = j
            pairs.append(
                {
                    "records": [j, index],
                    "ids": [other, pid],
                    "overlap_m2": g.intersection(q).area,
                    "equal": equal,
                }
            )
        pieces.append(
            {"index": index, "id": pid, "area_m2": g.area, "duplicate_of": duplicate}
        )
        if duplicate is None:
            keep.append(g)
    before = sh.union_all([p for i, p in features])
    after = sh.union_all(keep)
    return {
        "records": pieces,
        "pairs": pairs,
        "raw_m2": before.area,
        "unique_m2": after.area,
        "changed_m2": before.symmetric_difference(after).area,
        "needs_measurement": needs_measurement(before, after),
    }


def utah(r):
    k = r["id"]
    county = k.split("-")[1].title()
    prior = read(prev.OUT / (k + ".json"))
    best = prior["best"]
    ids = best.split("+")
    raw = read(W / (county + ".geo"))
    features = [
        (v["PARCEL_ID"], transform(mt.edge.xy, sh.geometry.shape(v["geom"])))
        for v in raw
    ]
    assert set(ids) == {i for i, g in features} and all(
        v["OWN_TYPE"] == "Private" for v in raw
    )
    check = {i: prior["contacts"][i]["ugrc"] for i in ids}
    for i in ids:
        parts = [p for j, p in features if j == i]
        assert len(parts) == check[i]["records"]
        assert abs(sh.union_all(parts).area - prior["contacts"][i]["area_m2"]) < 1e-6
    tables = {
        key: duplicates([(i, g) for i, g in features if i in key.split("+")])
        for key in prior["layouts"]
        if set(key.split("+")) <= set(ids) and prior["layouts"][key].get("return_m")
    }
    assert not any(t["needs_measurement"] for t in tables.values()), (
        "hold changed layout for native replay"
    )
    weber = county == "Weber"
    records = (
        read(W / "weber")
        if weber
        else {i: {"kind": "unverified", "block": None} for i in ids}
    )
    codes = {v["block"] for v in records.values()}
    same = None if None in codes else len(codes) == 1
    source = (
        dd.SOURCES[county]
        if weber
        else "https://www.ironcountyut.gov/department/assessor and /department/recorder (HTTP 403)"
    )
    cited = {
        key: {
            field: prior["layouts"][key][field]
            for field in ("vertical_m", "return_m", "days", "shortfall")
        }
        for key in tables
    }
    return dict(
        r,
        source=n.w.URLS["UT-" + county],
        county_source=source,
        records=records,
        same_owner=same,
        ownership="ownership_unverified (www.ironcountyut.gov)"
        if same is None
        else "one record"
        if same
        else "different records",
        ugrc=check,
        unions=tables,
        best=best,
        cited=cited,
        source_file="rank-w-mt-ut/" + k + ".json",
        remeasured=False,
    )


def measure(r):
    k = r["id"]
    assert qualified(read(W / (k + ".fit")))
    plan = read(W / (k + ".plan"))
    # The shared runner skips exact keys before route generation, including prior ledgers.
    path = W / (k + ".keys")
    save(path, plan["cites"])
    with patch.object(n, "CLAIMS", path):
        prev.measure(k)


def cite(r):
    file = "owner-blocks/west/id/layouts.json"
    v = next(v for v in read(prev.e.DOC / file)["rows"] if v["snowrecon_id"] == r["id"])
    assert sorted(v["lots"]) == sorted(r["lots"])
    other = "snowrecon_us_lidar_id_north.json"
    f = read(prev.e.D / other)["rows"]["OBW-ID-F31914889A127C51"]
    assert set(r["lots"]) < set(f["lots"])
    return dict(
        r,
        source=file,
        return_m=v["return_m"],
        vertical_m=v["vertical_m"],
        related={
            "source": "data/" + other,
            "id": f["id"],
            "lots": f["lots"],
            "return_m": f["metrics"]["return_m"],
        },
        outcome="cite only",
    )


def idaho(r):
    k = r["id"]
    d = read(W / (k + ".plan"))
    floor = read(W / (k + ".fit"))
    assert qualified(floor)
    lines = [
        f"US #{r['rank']} · {len(d['contacts']) - len(r['lots'])} adjoining lots · R0 floor {floor['floor_m']} m"
    ]
    results = {}
    high = {}
    dem = None
    if r["rank"] in (36, 39):
        assert d["layouts"].keys() == d["cites"].keys()
        if r["rank"] == 36:
            v = d["contacts"][r["lots"][0]]["idl"]
            lines.append(
                f"Boundary review · IDL overlaps the parent by {v['depth_m']} m ({v['area_m2']} m²)."
            )
        else:
            lines.append(
                "Three separate parent records. Both matching neighbours require boundary review."
            )
    else:
        results = read(W / (k + ".results"))
        assert results.keys() == d["layouts"].keys()
        high = read(W / (k + ".high"))
        dem = read(W / (k + ".dem"))
        assert {v["url"] for v in dem["windows"]} == set(read(W / (k + ".json")))
        for key, v in results.items():
            if v["status"] == "measured":
                v["traces"] = read(W / (key + ".paths"))
                v["terrain_assessment"] = v.pop("assessment")
                v["assessment"] = "unverified"
        lines.append(
            f"{sum(v['missing'] for v in high.values())} missing 1 m cells across eligible lots. {sum(bool(v['high']) for v in high.values())} lots with a measured high point within 5 m of mapped forest."
        )
    for i, v in d["contacts"].items():
        if v["reason"] == "boundary review" and i not in r["lots"]:
            lines.append(
                f"{i} · boundary review, IDL depth {v['idl']['depth_m']} m, PAD-US {v['pad']['depth_m']} m."
            )
    for lot in d["contacts"].values():
        for rel in lot["contacts"].values():
            rel["type"] = (
                "overlap"
                if rel["overlap_m2"]
                else "edge"
                if rel["shared_m"]
                else "corner"
            )
    for i, v in high.items():
        if v["high"]:
            lines.append(
                f"{i} · highest forest-edge cell {v['high']['elevation_m']} m, {v['high']['forest_m']} m from forest. {v['band_missing']} of {v['band_cells']} cells missing."
            )
    for key, source in d["cites"].items():
        results[key] = {"status": "prior", "citation": source}
    counts = dict(mt.Counter(v["status"] for v in results.values()))
    if counts:
        lines.append(
            " · ".join(
                f"{count} {status.replace('_', ' ')}"
                for status, count in counts.items()
            )
        )
    for key, v in results.items():
        if v["status"] == "measured":
            lines.append(
                f"{key} · {v['return_m']} m return ({v['return_m'] - 150:+} m vs 150 m), {v['vertical_m']} m above floor, {v['days']} days · terrain only, {v['terrain_assessment']}. "
                f"{v['pct_35p']}% ≥35°, longest run {v['steep_max_run_m']} m. Exposure above return {v['exposure']['area_m2']} m²."
            )
    parent = n.key(r["lots"])
    source = d["cites"].get(parent) or old().get(parent)
    if source:
        source = source.copy()
    if source and source["source"].endswith("pending_west.json"):
        match = next(v for v in read(n.ROOT / source["source"])["rows"] if v["id"] == k)
        assert n.key(match["lots"]) == parent
        source.update(baseline=match["baseline"], layout_id=k)
    if source and source.get("status") == "no_lidar":
        lines.append(
            "Prior parent lidar claim pending. Coverage alone does not verify a route."
        )
    gap = {
        "contacts": "gap",
        "layouts": "gap",
        "forest_high": "gap",
        "parent": source or "gap",
        "best_1m": "gap",
        "exposure": "gap",
        "margins": "gap",
    }
    return dict(
        r,
        before=gap,
        fit=floor,
        source=n.w.URLS[county(r)],
        management=IDL,
        contacts=d["contacts"],
        layouts=results,
        counts=counts,
        terrain_by_lot=high,
        dem=dem,
        outcome=lines[1:],
    ), lines


def publish():
    cards = {}
    handoff = {}
    access = read(n.ROOT / "docs/snowrecon_access.json")
    for r in UT + [prev.scope["MT-O70"]] + ID:
        k = r["id"]
        if r in UT:
            row = utah(r)
            v = row["cited"][row["best"]]
            lines = [
                f"Parcel check · {row['best']}",
                f"#473 terrain only · {v['return_m']} m return, {v['vertical_m']} m above floor.",
            ]
            if k.startswith("UT-WEBER"):
                assert (
                    row["same_owner"] is False
                    and len({v["block"] for v in row["records"].values()}) == 3
                )
                lines.append(
                    "Weber County confirms all three IDs under three different company records. UGRC combines three geometry records for 230440012. Separate negotiations may be needed."
                )
            else:
                assert len(row["unions"][row["best"]]["records"]) == 7 and not any(
                    v["equal"] for v in row["unions"][row["best"]]["pairs"]
                )
                lines.append(
                    "Seven distinct UGRC geometries across three IDs. Union unchanged. Iron County access blocked (403), ownership unverified."
                )
                lines.append(
                    "Two lots · 149.173095703125 m return, 0.826904296875 m short."
                )
            handoff[k] = dict(
                read(prev.OUT / "handoff.json")[k],
                **{
                    f: row[f]
                    for f in ["ownership", "records", "same_owner", "county_source"]
                },
            )
        elif k == "MT-O70":
            layers = mt_check()
            row = dict(
                r,
                sources={
                    "DNRC": n.ob.co.DNRC,
                    "Montana public": n.ob.mt.MT + "2",
                    "BLM SMA": dd.top.SMA,
                    "PAD-US": "PAD-US 4.0 fee, MT",
                },
                layers=layers,
                outcome="boundary_review",
                floor_m=None,
                source_file="rank-w-mt-ut/MT-O70.json",
            )
            lines = ["Boundary review · terrain only, no qualifying R0 floor"] + [
                f"{name} · {v['depth_m']} m deep, {v['area_m2']} m²."
                for name, v in layers.items()
                if "union" not in name
            ]
        elif r == ID[-1]:
            row = cite(r)
            lines = [
                "US #49 · prior measurement only",
                f"Exact pair · {row['return_m']} m return, {row['vertical_m']} m above floor. The #416 trio adds 43N07E030200 and is a different layout.",
            ]
        else:
            row, lines = idaho(r)
            handoff[k] = {
                "parent": n.key(r["lots"]),
                "lead": False,
                "terrain_candidates": [
                    key
                    for key, v in row["layouts"].items()
                    if v.get("terrain_assessment")
                    in ("pass", "steep terrain review", "discretion")
                ],
                "added_lots": sorted(
                    {
                        i
                        for key, v in row["layouts"].items()
                        if v["status"] == "measured"
                        for i in key.split("+")
                    }
                    - set(r["lots"])
                ),
            }
        cards[k] = {"tab": r["tab"], "lines": lines}
        save(OUT / (k + ".json"), dict(row, travel_km=n.travel(access, k), lead=False))
    save(OUT / "handoff.json", handoff)
    save(OUT / "cards.json", cards)
    end = subprocess.check_output(["df", "-k", "."], text=True)
    samples = [
        int(v.split()[3]) * 1024
        for v in (
            (W / "start").read_text() + (W / "disk").read_text() + end
        ).splitlines()
        if v.startswith("/dev/")
    ]
    n.guard()
    save(
        OUT / "run.json",
        {
            "start_free": samples[0],
            "end_free": samples[-1],
            "minimum_sample": min(samples),
            "reserved_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
        },
    )


def main():
    import sys

    prev.configure()
    n.guard()
    if sys.argv[1] == "collect":
        W.mkdir(exist_ok=True)
        with (W / "bytes").open("x") as meter:
            meter.write("0")
        (W / "start").write_text(subprocess.check_output(["df", "-k", "."], text=True))
        verify()
        boundary()
        overlay("MT")
        trees = mt.edge.layers("id")
        cites = old()
        for r in ID[:-1]:
            adjoining(r)
            overlay(r["id"])
            plan(r, trees, cites)
        setup()
        for r in ID[2:-1]:
            metadata(r["id"])
    elif sys.argv[1] == "terrain":
        setup()
        tiles(ID[2:-1])
        for r in ID[2:-1]:
            measure(r)
    elif sys.argv[1] == "publish":
        publish()
    else:
        raise ValueError("collect, terrain or publish")


if __name__ == "__main__":
    main()
