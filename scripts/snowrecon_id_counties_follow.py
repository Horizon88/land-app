"""Follow #366's exact parcel sets. Published tiers stay fixed."""

import gzip
import hashlib
import json
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh
import snowrecon_dd_west as dd
import snowrecon_fs_edge_id_counties as c
from scipy.sparse.csgraph import breadth_first_order
from shapely.ops import transform
from snowrecon_fs_edge_id_counties import e, read, save

W = Path(os.environ.get("ID_FOLLOW_WORK", e.ROOT / ".west/id-counties-follow"))
OUT = e.ROOT / "data/snowrecon_us_id_counties_follow.json"
DECK = c.OUT / "id-counties.json"
CARDS = read(DECK)["rows"]
LEDGER = json.loads(gzip.decompress((c.INFO / "ledger.json.gz").read_bytes()))
ROWS = [v for a in LEDGER for v in a["layouts"]]
BEN = next(r for r in CARDS if r["tier"] == "discretion")
PENDING = next(r for r in CARDS if r["tier"] == "pending_lidar")
LANE = "ID-COUNTIES-FOLLOW"


def uid(r):
    return r["snowrecon_id"]


def targets():
    return sorted(
        [
            r
            for r in ROWS
            if r["tier_10m"] == "fail"
            and set(r.get("check", {}).get("misses", {})) == {"steep"}
        ],
        key=lambda r: (bool(r["known_lots"]), -r["return_10m"]),
    )


def members(r):
    return {k.split(":")[1] for k in r["lots"]}


def exact_claims(existing, layouts):
    """Rebuild this lane without reserving fragments of overlapping layouts."""
    data = {k: v for k, v in existing.items() if v["lane"] != LANE}
    used = {p for k in data for p in k.split("+")}
    for key, row, status in layouts:
        lots = members(row)
        if not lots or lots & used:
            continue
        data["+".join(sorted(lots))] = {
            "lane": LANE,
            "id": key,
            "source": str(OUT.relative_to(e.ROOT)),
            "status": status,
        }
        used.update(lots)
    return data


def reservations(data):
    return exact_claims(
        data, ((uid(r), r, "reserved") for r in [BEN, PENDING, *targets()])
    )


def claim():
    data = reservations(read(c.shared.CLAIMS))
    c.shared.CLAIMS.write_text(json.dumps(data, indent=2) + "\n")


def require_claims():
    data = read(c.shared.CLAIMS)
    assert data == reservations(data), "Run claim before measuring complete layouts"


def publish_claims(checks):
    # A pending retry or a 10 m screen is not a completed lidar measurement.
    layouts = (
        (key, row, row["route_check"]["status"])
        for key, row in sorted(
            checks.items(), key=lambda item: (len(item[1]["lots"]), item[0])
        )
        if row.get("window")
        and row["route_check"]["status"]
        in {"confirmed", "confirmed_with_steep_review", "weakened", "fails_on_lidar"}
    )
    data = exact_claims(read(c.shared.CLAIMS), layouts)
    c.shared.CLAIMS.write_text(json.dumps(data, indent=2) + "\n")


def parcels(county, ids):
    assert all(c.valid(v) for v in ids)
    field = c.fields(county).split(",")[0]
    where = field + " IN (" + ",".join("'" + p + "'" for p in sorted(ids)) + ")"
    n = c.call(county, where=where, returnCountOnly="true")["count"]
    oids = c.call(county, where=where, returnIdsOnly="true")["objectIds"]
    assert n == len(set(oids))
    return {r["pid"]: (r, t) for r, t in c.parcel(county, oids) if r["pid"] in ids}


def geometry():
    require_claims()
    c.W = W
    c.configure()
    groups = defaultdict(set)
    for row in targets() + CARDS:
        for k in row["lots"]:
            county, pid = k.split(":")
            groups[county].add(pid)
    layers = e.layers("id")
    for county, ids in groups.items():
        lots = parcels(county, ids)
        print(county, len(lots), len(ids), flush=True)
        for r in targets():
            if not r["lots"][0].startswith(county + ":"):
                continue
            assert members(r) <= lots.keys()
            tokens = {lots[k][1] for k in members(r)}
            assert len(tokens) == 1 and None not in tokens
            shapes = []
            for key in r["lots"]:
                item = lots[key.split(":")[1]][0]
                info = e.inspect_lot(item, layers)
                shapes.append(sh.from_wkb(info["shape"]))
            p = sh.union_all(shapes)
            assert abs(p.area / 4046.8564224 - r["acres"]) < 0.01
            geo = transform(e.ll, sh.set_precision(p, 0.0001))
            save(
                W / (uid(r) + ".input"),
                dict(
                    r,
                    geometry=sh.geometry.mapping(geo),
                    lat=geo.centroid.y,
                    lon=geo.centroid.x,
                ),
            )
    for r in [BEN, PENDING]:
        save(W / (uid(r) + ".input"), r)


def acquire():
    require_claims()
    e.W = W
    rows = [read(W / (uid(r) + ".input")) for r in targets()]
    batches = [
        [r for r in rows if not r["known_lots"]],
        [BEN],
        [PENDING],
        [r for r in rows if r["known_lots"]],
    ]
    e.lidar(lambda: batches)


rt = e.west.rt


def cells_hit(path, steep):
    # Enumerate both side cells on a D8 diagonal. A corner counts.
    if not path:
        return None
    cells = set(path)
    w = steep.shape[1]
    for step in range(1, len(path)):
        i, j = path[step - 1], path[step]
        y, x = divmod(int(i), w)
        Y, X = divmod(int(j), w)
        assert max(abs(x - X), abs(y - Y)) <= 1
        if y != Y and x != X:
            cells.update((y * w + X, Y * w + x))
    return sum(bool(steep.flat[i]) for i in cells)


def alternative(r, z, t):
    _, p, _ = rt.project(r)
    inside = e.geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    peak = int(np.where(inside, z, -np.inf).argmax())
    safe = inside & (slope <= 35)
    if not safe.flat[peak]:
        return None, "summit in steep cell"
    edges = rt.links(z, safe, p, t)
    a, b, length, grade = edges
    ok = np.abs(grade) <= 25
    graph = rt.csr_matrix((length[ok], (a[ok], b[ok])), shape=(z.size, z.size))
    connected = breadth_first_order(
        graph, peak, directed=False, return_predecessors=False
    )
    valid = np.zeros(z.size, dtype=bool)
    valid[connected] = True
    ok &= valid[a] & valid[b]
    line = rt.descent(tuple(k[ok] for k in edges), z, slope, r["floor_m"])
    if not line:
        return None, "no safe descent in summit component"
    # Recalculate capacity and road reach from this descent's own base.
    ascent = rt.ascent
    with (
        patch.object(rt, "descent", return_value=line),
        patch.object(
            rt,
            "ascent",
            side_effect=lambda _, grid, start, end, limit: ascent(
                edges, grid, start, end, limit
            ),
        ),
    ):
        m, _ = e.west.measure(r, z, t, False, W)
    return m, None


def classify(r, z, t, m):
    epsg, _p, _inv = rt.project(r)
    fwd = e.Transformer.from_crs(4326, epsg, always_xy=True).transform
    steep = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a)))) > 35

    def count(line):
        if not line:
            return None
        return cells_hit(
            [
                int(np.ravel_multi_index(e.rio.transform.rowcol(t, *fwd(*pt)), z.shape))
                for pt in line["polyline"]
            ],
            steep,
        )

    cat = count(m["cat"])
    ret = count(m["return_line"])
    m.update(cat_steep_cells=cat, return_steep_cells=ret)
    # Preserve the shared strict route verdict alongside the standing discretion proposal.
    proposal = e.west.evaluate_site(r, m)
    decision = e.verdict(r, m, z, t)
    return dict(
        **decision,
        route_check=proposal,
        cat_hits=cat,
        return_hits=ret,
        vertical_m=m["vert_above_floor_m"],
        return_m=m["return_m"],
        steep_max_run_m=m["steep_max_run_m"],
        days=m["days"],
        gates=m["gates"],
    )


def measure_one(r, z, t):
    m, _ = e.west.measure(r, z, t, False, W)
    first = classify(r, z, t, m)
    other, reason = alternative(r, z, t)
    second = classify(r, z, t, other) if other else None
    better = second and (e.RANK.index(second["tier"]), -second["return_m"]) < (
        e.RANK.index(first["tier"]),
        -first["return_m"],
    )
    chosen = second if better else first
    output = dict(
        chosen,
        original=first,
        alternative=second,
        reason=reason,
        selected="alternative" if better else "original",
    )
    metrics = other if better else m
    output["routes"] = {
        k: metrics[k] for k in ["cat", "return_line", "tracked", "private_road"]
    }
    if other:
        output["alternative_lines"] = {
            k: other[k]["polyline"] if other[k] else [] for k in ("cat", "return_line")
        }
    return output


def run():
    require_claims()
    for file in sorted(W.glob("*.source"), key=lambda f: uid(targets()[0]) != f.stem):
        src = read(file)
        if src.get("reason"):
            continue
        with np.load(file.with_suffix(".npz")) as data:
            z = data["z"]
            t = e.Affine(*data["t"])
        assert hashlib.sha256(z.astype("<f4").tobytes()).hexdigest() == src["sha256"]
        for k in src["layouts"]:
            dest = W / (k + ".result")
            if dest.exists() and "route_check" in read(dest):
                continue
            e.guard()
            r = read(W / (k + ".input"))
            _, p, _ = rt.project(r)
            win = (
                e.rio.windows.from_bounds(*p.buffer(10).bounds, t)
                .round_offsets()
                .round_lengths()
            )
            result = measure_one(
                r, z[win.toslices()].astype(float), e.rio.windows.transform(win, t)
            )
            save(dest, result)
            print(
                k,
                result["tier"],
                result["return_m"],
                result["cat_hits"],
                result["return_hits"],
                result["reason"],
                flush=True,
            )


def regression():
    # Replay the exact #366 tile windows. GDAL's bilinear kernel depends on crop extent.
    require_claims()
    e.W = W
    src = read(c.INFO / "report.json")["sources"][uid(BEN)]
    x, y, X, Y = src["bounds"]
    t = e.Affine(3, 0, x, 0, -3, Y)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
    meter = e.Meter()
    vars(meter).update(read(W / "meter"))
    try:
        with (
            patch.object(e.west.prior, "LIMIT", e.LIMIT),
            e.west.prior.gateway(meter) as register,
        ):
            for tile in src["tiles"]:
                with e.rio.open(register(tile["url"])) as ds:
                    assert ds.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
                    w = ds.window(*tile["bounds"]).round_lengths()
                    raw = ds.read(1, window=w, masked=True).filled(np.nan)
                    tmp = np.full_like(z, np.nan)
                    e.reproject(
                        raw,
                        tmp,
                        src_transform=ds.window_transform(w),
                        src_crs=ds.crs,
                        dst_crs=src["epsg"],
                        dst_transform=t,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        resampling=e.Resampling.bilinear,
                    )
                    np.copyto(z, tmp, where=np.isnan(z))
    finally:
        save(W / "meter", vars(meter))
    _, p, _ = rt.project(BEN)
    win = (
        e.rio.windows.from_bounds(*p.buffer(10).bounds, t)
        .round_offsets()
        .round_lengths()
    )
    result = measure_one(
        BEN, z[win.toslices()].astype(float), e.rio.windows.transform(win, t)
    )
    print(result["return_m"], BEN["return_m"])
    assert result["return_m"] == BEN["return_m"] and result["tier"] == BEN["tier"]
    save(W / "regression", result)


def retry():
    e.W = W
    save(W / "sites" / (uid(PENDING) + ".json"), PENDING)
    e.retry_gaps()


def leads():
    return [r for r in CARDS if r["tier"] in ("discretion", "steep_review")] + [
        read(W / (uid(r) + ".input")) for r in (targets()[0], targets()[-1])
    ]


def winter(row):
    county = row["lots"][0].split(":")[0]
    url = dd.winter.LAYERS["ITD reporting"][0] + "/query"
    box = sh.geometry.shape(row["geometry"]).bounds
    params = {
        "f": "json",
        "where": "1=1",
        "geometryType": "esriGeometryEnvelope",
        "geometry": ",".join(map(str, box)),
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "returnCountOnly": "true",
    }
    try:
        service = dd.cite(
            url, params, hits=dd.get(url, params).json()["count"], role="reporting only"
        )
    except (dd.requests.RequestException, ValueError, KeyError):
        service = dd.cite(url, params, "ITD query unavailable")
    query = {
        "q": f'"{county} County" Idaho (plow OR "snow routes" OR "winter maintenance") AND type:"Feature Service"',
        "f": "json",
        "num": 100,
    }
    try:
        county_sources = dd.cite(
            dd.SEARCH,
            query,
            hits=dd.get(dd.SEARCH, query).json()["total"],
            role="catalog discovery only",
        )
    except (dd.requests.RequestException, ValueError, KeyError):
        county_sources = dd.cite(dd.SEARCH, query, "catalog unavailable")
    return {
        "status": "not_checked",
        "value": "unknown",
        "reason": "ITD reporting and county catalog searches cannot verify plowing along the entire approach.",
        "sources": [service, county_sources],
    }


def diligence():
    c.W = W
    c.configure()
    dd.WORK = W
    rows = leads()
    counties = {r["lots"][0].split(":")[0] for r in rows}
    with ThreadPoolExecutor(5) as pool:
        searches = [pool.submit(dd.notices, "ID", k) for k in counties]
        roads = {uid(r): pool.submit(winter, r) for r in rows}
        with patch.multiple(
            dd,
            BASE="759ee8ee9ac4bcc9a24fa223ead686327912464e",
            sites=lambda: [
                dict(r, id=uid(r), parcels=sorted(members(r))) for r in rows
            ],
        ):
            sales = dd.listings()
        for f in searches:
            f.result()
        for r in rows:
            county = r["lots"][0].split(":")[0]
            pad = dd.pad(dict(r, state="ID"))
            p = transform(e.xy, sh.geometry.shape(r["geometry"]))
            overlap = sh.union_all(
                [
                    transform(e.xy, sh.geometry.shape(v["geometry"]))
                    for v in pad["features"]
                ]
            )
            pad.update(
                status="checked",
                area_m2=p.area,
                easement_pct=100 * overlap.area / p.area,
            )
            try:
                parcels_by_id = parcels(county, members(r))
                tokens = [v for _, v in parcels_by_id.values() if v]
                types = {dd.classify(" ".join(t)) for t in tokens}
                kind = (
                    types.pop()
                    if len(types) == 1 and len(tokens) == len(members(r))
                    else "unknown"
                )
            except (RuntimeError, ValueError, KeyError):
                kind = "unknown"
            owner = dd.cite(
                c.SERVICES[county][0],
                sorted(members(r)),
                None
                if kind != "unknown"
                else "No verified entity class from public data",
                value=kind,
            )
            hits = sum(v["point_hits"] + v["token_hits"] for v in sales[uid(r)])
            sale = (
                {
                    "status": "checked",
                    "value": "no_listing_found",
                    "sources": sales[uid(r)],
                }
                if not hits
                else {
                    "status": "not_checked",
                    "value": "unknown",
                    "reason": "Candidate listings require manual match",
                    "sources": sales[uid(r)],
                }
            )
            data = {
                "owner_type": owner,
                "easement": pad,
                "land_swap": {
                    "status": "not_checked",
                    "value": "unknown",
                    "reason": "No parcel-specific exchange determination from public notices.",
                    "sources": read(W / (county + ".notices")),
                },
                "deed_limits": {
                    "status": "not_checked",
                    "value": "unknown",
                    "reason": county + " County recorder or title review required",
                },
                "winter": roads[uid(r)].result(),
                "sale": sale,
            }
            save(W / (uid(r) + ".dd"), data)
            print(uid(r), kind, pad["easement_pct"], sale["value"], flush=True)


def block(row):
    return next(
        b for a in LEDGER for b in a["blocks"] if b["block_id"] == row["block_id"]
    )


def neighbors():
    c.W = W
    c.configure()
    for row in CARDS:
        if row["tier"] not in ("discretion", "near"):
            continue
        v = block(row)["lots"][row["lots"][0]]
        county, pid = row["lots"][0].split(":")
        ids = {pid} | {k.split(":")[1] for k in v["neighbors"]}
        lots = parcels(county, ids)
        assert set(lots) == ids
        anchor = lots[pid][1]
        audited = {}
        for name in v["neighbors"]:
            k = name.split(":")[1]
            item, t = lots[k]
            same = bool(t and anchor == t)
            assert same == (name in v["same"])
            current = e.polygon(sh.geometry.shape(lots[pid][0]["geometry"]))
            other = e.polygon(sh.geometry.shape(item["geometry"]))
            border = current.intersection(other)
            assert current.touches(other) and border.length > 0
            audited[name] = {
                "shared_edge_m": transform(e.xy, border).length,
                "same_owner": same,
                "basis": "recorded name" if anchor and t else "unknown",
                "outcome": "tested"
                if same
                else "public"
                if item["public"]
                else "different recorded name"
                if t
                else "unverified",
            }
        save(W / (uid(row) + ".neighbors"), audited)
        print(uid(row), len(audited), len(v["same"]), flush=True)


def boundary():
    url = "https://services5.arcgis.com/ZopoLvPkBp5W7W8U/arcgis/rest/services/1_publishToArcGisOnline_author_roads/FeatureServer/2/query"
    for r in leads():
        if not r["lots"][0].startswith("Boundary:"):
            continue
        p = sh.geometry.shape(r["geometry"])
        query = {
            "f": "geojson",
            "where": "snow_plow IS NOT NULL",
            "geometryType": "esriGeometryEnvelope",
            "geometry": ",".join(map(str, p.bounds)),
            "spatialRel": "esriSpatialRelIntersects",
            "inSR": 4326,
            "outSR": 4326,
            "outFields": "OBJECTID",
            "returnGeometry": "true",
        }
        try:
            hits = dd.get(url, query).json()["features"]
            source = dd.cite(
                url,
                query,
                intersecting_segments=sum(
                    p.intersects(sh.geometry.shape(v["geometry"])) for v in hits
                ),
                role="non-null plow field only; no verified service schedule",
            )
        except (KeyError, ValueError, dd.requests.RequestException):
            source = dd.cite(url, query, "County plow layer unavailable")
        save(W / (uid(r) + ".plow"), source)
        print(uid(r), source["status"], source.get("intersecting_segments"))


def proposal(v):
    check = v["route_check"]
    if (
        check["status"] == "weakened"
        and check["steep_review"]
        and v["cat_hits"] == v["return_hits"] == 0
    ):
        assert set(check["misses"]) == {"intermediate"}
        assert -e.us.CFG["discretion_margin_m"] <= check["misses"]["intermediate"] < 0
        return "discretion"
    return v["tier"]


def audit_neighbors(card, measured):
    anchor = card["lots"][0]
    data = read(W / (uid(card) + ".neighbors"))
    rows = []
    for r in ROWS:
        if card["block_id"] != r["block_id"] or anchor not in r["lots"]:
            continue
        item = {
            k: r.get(k)
            for k in (
                "lots",
                "tier_10m",
                "return_10m",
                "return_m",
                "days",
                "tier",
                "lidar_class",
                "binding_gate",
                "margin",
                "cat_hits",
                "return_hits",
            )
        }
        item["id"] = uid(r)
        if uid(r) in measured:
            v = measured[uid(r)]
            item.update(
                tier=v["proposed_tier"],
                lidar_class=v["route_check"]["status"],
                binding_gate="intermediate",
                margin=v["route_check"]["shortfall"]["margin"],
                return_m=v["return_m"],
                days=v["days"],
                cat_hits=v["cat_hits"],
                return_hits=v["return_hits"],
            )
        rows.append(item)
        if len(r["lots"]) == 2:
            other = next(k for k in r["lots"] if k != anchor)
            data[other]["layout"] = uid(r)
    assert all(("layout" in v) == v["same_owner"] for v in data.values())
    return {"adjoining": data, "layouts": rows}


def publish():
    require_claims()
    sources = {f.stem: read(f) for f in W.glob("*.source")}
    meter = read(W / "meter")
    assert meter["used"] <= e.LIMIT
    checks = {}
    lines = {}
    for row in targets() + [BEN]:
        key = uid(row)
        v = read(W / (key + ".result"))
        v.update(
            lots=row["lots"],
            road_m=row["road_m"],
            known_site_variant=bool(row.get("known_lots")),
            return_10m=row["return_10m"],
            relief_10m=row["relief_m"] if row != BEN else row["relief_10m"],
            proposed_tier=proposal(v),
            penalty_points=e.rules.CONFIG["steep_penalty_points"]
            if v["route_check"]["steep_review"]
            else 0,
            window=next(k for k, d in sources.items() if key in d["layouts"]),
        )
        # Deduplicate identical path geometry, never metrics or decisions.
        paths = dict(v.pop("routes"), alternative=v.pop("alternative_lines", None))
        line_id = hashlib.sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest()
        lines[line_id] = paths
        v["route_key"] = line_id
        checks[key] = v
    diligence = {}
    for row in leads():
        key = uid(row)
        d = read(W / (key + ".dd"))
        if (W / (key + ".plow")).exists():
            d["winter"]["sources"].append(read(W / (key + ".plow")))
        diligence[key] = d
    sites = {}
    for card in CARDS:
        key = uid(card)
        c.label_coarse(card)
        site = {
            "lots": card["lots"],
            "published_tier": card["tier"],
            "proposed_tier": card["tier"],
            "final_class": card["lidar_class"],
        }
        if card["tier"] in ("near", "discretion"):
            site.update(audit_neighbors(card, checks))
            n = len(site["adjoining"])
            same = sum(v["same_owner"] for v in site["adjoining"].values())
            count = len(site["layouts"])
            label = f"{n} adjoining lots · {same} matching · {count} layout" + (
                "s" if count != 1 else ""
            )
            if card["tier"] == "near":
                site["final_class"] = "capacity_near_10m"
                label += f" · capacity {card['days']} days, no passing extension"
            else:
                best = checks[uid(targets()[0])]
                label += f" · 26 steep-only layouts rechecked on 1 m. Five-lot return {best['return_m']} m · {-best['route_check']['shortfall']['margin']} m short · cat/return steep hits {best['cat_hits']}/{best['return_hits']} · discretion with steep review only"
        elif card["tier"] == "pending_lidar":
            src = sources[key]
            missing = src.get("retry", {}).get("missing_cells", {}).get(key)
            if not src.get("reason") or missing == 0:
                raise RuntimeError(
                    "Coverage changed. Re-evaluate Clearwater before publication."
                )
            site.update(
                final_class="pending_retry", host=src["host"], missing_cells=missing
            )
            label = (
                f"1 m retry incomplete · {missing:,} missing cells · no terrain filled"
                if missing
                else f"1 m retry pending · {src['host']}"
            )
        else:
            label = (
                "1 m confirmed for steep review only · cat and return avoid steep cells"
            )
        card["lidar_followup"] = label
        if key in diligence:
            d = diligence[key]
            card["dd_date"] = dd.TODAY
            card["dd_lines"] = [
                "Owner type · " + d["owner_type"]["value"].replace("_", " "),
                "PAD-US easement overlap · " + str(d["easement"]["easement_pct"]) + "%",
                "Land exchange and deed limits · unknown",
                "Winter road service · unknown",
                "Listing search · " + d["sale"]["value"].replace("_", " "),
            ]
        sites[key] = site
    for r in ROWS:
        c.label_coarse(r)
    (c.INFO / "ledger.json.gz").write_bytes(
        gzip.compress(
            json.dumps(LEDGER, separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )
    handoff = c.INFO / "handoff_dd.json"
    stub = read(handoff)
    for site in stub["sites"]:
        if site["id"] in diligence:
            checked = diligence[site["id"]]
            site.update(
                owner_type=checked["owner_type"]["value"],
                sale_status=checked["sale"]["value"],
                easement_map="PAD-US 4.0",
                easement_pct=checked["easement"]["easement_pct"],
            )
    save(handoff, stub)
    save(DECK, {"rows": CARDS})
    save(
        OUT,
        {
            "date": dd.TODAY,
            "sites": sites,
            "rechecks": checks,
            "routes": lines,
            "diligence": diligence,
            "regression": read(W / "regression"),
            "sources": sources,
            "meter": dict(meter, limit=e.LIMIT, end=e.guard()),
        },
    )
    publish_claims(checks)


if __name__ == "__main__":
    e.guard()
    W.mkdir(exist_ok=True, parents=True)
    actions = (
        claim,
        geometry,
        acquire,
        run,
        retry,
        regression,
        diligence,
        boundary,
        neighbors,
        publish,
    )
    {f.__name__: f for f in actions}[sys.argv[1]]()
