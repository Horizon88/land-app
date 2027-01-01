"""Revisit Idaho County and Blaine with the published SEARCH-GATE-2 module."""

import json
import re
from datetime import timezone
from unittest.mock import patch

import snowrecon_bitterroot80 as c
import snowrecon_us72 as cats
from snowrecon_bitterroot80 import W, a, b, edge, gate, m, np, read, save, sh, transform
from snowrecon_dd_mt import classify

D = c.DOC.parent / "id83"


def clip(geos):
    inventory = {}
    raw = {}
    with c.focused():
        for i, q in geos.items():
            p, pad = a.private("ID", q)
            raw[i] = {"original": q.wkb_hex, "private": p.wkb_hex}
            inventory[i] = {"pad": pad}
    save(W / "ID.geo", raw)
    save(W / "ID-inventory.json", inventory)
    if hasattr(a.shape, "cache_clear"):
        a.shape.cache_clear()
    with patch.object(a.m.top, "SMA", c.park.SMA), patch.object(a, "OUT", W):
        for i in raw:
            a.layer_check(("ID", i))
    c.idl()
    c.merge_layers()
    return {
        i: max(
            sh.get_parts(sh.from_wkb(read(W / "ID.work" / (i + ".land"))["private"])),
            key=lambda x: x.area,
        )
        for i in raw
    }


def root():
    i = "11800"
    ((_, lot, _, _, _, geo),) = c.lots("ID", [i])
    assert lot == "RP38N14E270010A"
    q = edge.polygon(transform(edge.xy, sh.geometry.shape(geo)))
    p = clip({i: q})[i]
    print(q.area, p.area)
    k = "IDW13"
    save(W / (k + ".json"), [read(c.DOC / "run.json")["grids"][k]["windows"][0]["url"]])
    save(W / "jobs", {k: b.n.row(k, transform(edge.ll, p))})
    c.native()


def gap():
    import hashlib

    from affine import Affine

    k = "IDW13"
    job = read(W / "jobs")[k]
    z, t = a.m.raster(W / k)
    grid = read(W / k / "block.info")
    assert (
        hashlib.sha256(z.tobytes()).hexdigest()
        == grid["sha256"]
        == read(c.DOC / "run.json")["grids"][k]["sha256"]
    )
    epsg, p, _ = gate.rt.project(job)
    fit = gate.site_fit(sh.geometry.shape(job["geometry"]))
    assert fit["floor_m"] == 1440.6985506877672
    small = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    t3 = t * Affine.scale(3)
    a.e.reproject(
        z,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=a.e.Resampling.bilinear,
    )
    h = small.astype(float)
    mask = a.m.nw.a.geometry_mask([p], h.shape, t3, invert=True)
    slope = a.e.slope(h, 3)
    u, v, _, grade = gate.rt.links(h, mask, p, t3)
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[u] & band.flat[v] & (abs(grade) >= 15) & (abs(grade) <= 25)
    lo = np.where(grade[ok] > 0, u[ok], v[ok])
    hi = np.where(grade[ok] > 0, v[ok], u[ok])
    # Every arc goes strictly downhill. Propagate the lowest reachable
    # endpoint to every start, including starts below the R0 floor.
    end = np.arange(h.size)
    for j in np.argsort(h.flat[hi]):
        x, y = hi[j], lo[j]
        if h.flat[end[y]] < h.flat[end[x]]:
            end[x] = end[y]
    starts = np.unique(hi)
    drops = h.flat[starts] - h.flat[end[starts]]
    ids = np.argsort(-drops)
    print(drops[ids[:6]])
    assert drops.max() == 147.969970703125
    save(
        D / "gap.json",
        {
            "grid": grid,
            "identity": read(W / (k + ".identity")),
            "fit": fit,
            "arcs": len(hi),
            "starts": len(starts),
            "ends": len(np.unique(end[starts])),
            "reaching150": int(sum(drops >= 150)),
            "best": [
                {
                    "start": int(starts[j]),
                    "end": int(end[starts[j]]),
                    "drop_m": drops[j],
                }
                for j in ids[:10]
            ],
            "short_m": 150 - drops.max(),
            "decision": "discretion_final",
        },
    )


def query(county, **kw):
    fields = (
        "OBJECTID,PS_PAR_15,Parcel_ID,ML_OWNR_NM,NotforPublic,PS_MAIL_A1,PS_MAIL_A2,PS_MAIL_CT,PS_MAIL_ST,PS_MAIL_ZP,PS_LEGAL_1"
        if county == "Idaho"
        else "FID,Parcel_Num,Owner1,Owner2,Mail_Adrs1,Mail_Adrs2,Mail_Adrs3,Mail_Adrs4,Mail_Adrs5,Zone_Code,Lgl_Desc1,Ttl_MktVal,Ttl_ComVal,Ttl_ResVal,Ttl_MfdVal"
    )
    with patch.object(m.u, "disk_sample", b.rb.disk):
        d = m.post(
            m.source(county)[0],
            f="geojson",
            outFields=fields,
            outSR=4326,
            geometryPrecision=9,
            spatialRel="esriSpatialRelIntersects",
            inSR=4326,
            **kw,
        )
    if d.get("properties", {}).get("exceededTransferLimit"):
        offset = kw.get("resultOffset", 0) + len(d["features"])
        assert len(d["features"]) > 0
        rest = query(county, **dict(kw, resultOffset=offset))
    else:
        rest = []
    return [
        (
            f["properties"],
            edge.polygon(transform(edge.xy, sh.geometry.shape(f["geometry"]))),
        )
        for f in d["features"]
        if f["geometry"]
    ] + rest


def around(county, p):
    return query(
        county,
        geometry=",".join(map(str, transform(edge.ll, p.buffer(8)).bounds)),
        geometryType="esriGeometryEnvelope",
    )


def blaine():
    (f,) = [
        f
        for f in read(D.parent / "id76/terrain.geojson")["features"]
        if f["properties"]["status"] == "pending_retry"
    ]
    line = transform(edge.xy, sh.geometry.shape(f["geometry"]))
    rows = query(
        "Blaine",
        geometry=json.dumps({"paths": [f["geometry"]["coordinates"]]}),
        geometryType="esriGeometryPolyline",
    )
    return [
        (v, g, line.intersection(g).length)
        for v, g in rows
        if not m.adapter.PUBLIC.search(edge.ob.normalize(v["Owner1"]) or "")
    ]


def person(v):
    if str(v.get("NotforPublic")).lower() in ("1", "true", "y", "yes"):
        return ()
    return tuple(
        t
        for key in ("ML_OWNR_NM", "Owner1", "Owner2")
        if (t := edge.ob.normalize(v.get(key) or ""))
    )


def address(v):
    if not person(v):
        return None
    if "Owner1" in v:
        lines = [
            v[k].strip()
            for k in v
            if k.startswith("Mail_Adrs") and (v[k] or "").strip()
        ]
        if len(lines) < 2:
            return None
        parts = lines[-1].rsplit(None, 1)
        if len(parts) != 2:
            return None
        return cats.ut.tuple_key(" ".join(lines[:-1]), *parts)
    if not all((v[k] or "").strip() for k in ("PS_MAIL_CT", "PS_MAIL_ST")):
        return None
    return cats.ut.tuple_key(
        " ".join((v[k] or "").strip() for k in ("PS_MAIL_A1", "PS_MAIL_A2")).strip(),
        " ".join(v[k] or "" for k in ("PS_MAIL_CT", "PS_MAIL_ST")),
        v["PS_MAIL_ZP"],
    )


def key(v):
    return (
        v.get("Parcel_Num") or v.get("Parcel_ID") or v.get("PS_PAR_15") or ""
    ).strip()


def connected(p, q):
    return p.boundary.intersection(q.boundary).length > 0


def ring(county, v, g):
    out = []
    for other, p in around(county, g):
        if key(v) == key(other) or p.distance(g) > 5:
            continue
        out.append(
            (
                other,
                p,
                dict(
                    lot=key(other),
                    same=bool(person(v) and person(v) == person(other)),
                    edge=connected(g, p),
                    **a.b.contact(g, p),
                ),
            )
        )
    return out


def reference(county, point):
    # Intersect original county parcels with operating footprints, not envelopes.
    data = read(W / "shapes")
    features = []
    kinds = []
    for x in data:
        g = sh.from_wkb(x["g"])
        if g.distance(point) > 2:
            continue
        proj = b.n.w.projector(point.x)[0]
        if transform(proj, g).distance(transform(proj, point)) <= 100000:
            kinds.append(x["kind"])
            features.append(
                g
                if x["kind"] == "ski_areas"
                else transform(
                    b.n.w.projector(point.x)[1], transform(proj, g).buffer(25)
                )
            )
    refs = {}
    tree = sh.STRtree([transform(edge.xy, g) for g in features])
    for g in sh.get_parts(sh.union_all(features)):
        from shapely.geometry.polygon import orient

        poly = orient(g, sign=-1)
        for v, p in query(
            county,
            geometry=json.dumps({"rings": [list(poly.exterior.coords)]}),
            geometryType="esriGeometryPolygon",
        ):
            if p.intersects(transform(edge.xy, g)):
                types = {
                    kinds[j]
                    for j in tree.query(p, predicate="intersects")
                    if p.intersection(tree.geometries[j]).area > 0
                }
                refs[key(v)] = (v, types)
    return list(refs.values()), len(features)


def exact_match(unit, units):
    return bool(unit and len(unit) >= 4 and all(unit) and unit in units)


def classify_match(types, near=False, verified=False, club=False):
    return gate.land_status(
        affiliated=verified or "ski_areas" in types,
        near=near or bool(types),
        irs_category="ski_or_club" if club else None,
    )


def subject_land(types, lot, trigger, operator, club=False):
    # The combined map trigger includes buffered runs. Check polygons
    # independently even when a run is closer than the ski-area boundary.
    inside = False
    if trigger:
        project = b.n.w.projector(lot.centroid.x)[0]
        subject = transform(project, lot)
        bounds = lot.buffer(0.001).envelope
        for feature in read(W / "shapes"):
            if feature["kind"] != "ski_areas":
                continue
            polygon = sh.from_wkb(feature["g"])
            if (
                bounds.intersects(polygon)
                and subject.distance(transform(project, polygon)) <= 5
            ):
                inside = True
                break
    return classify_match(types, near=trigger, verified=inside or operator, club=club)


def screen():
    import csv
    import hashlib
    import io

    with patch.object(m, "W", W):
        if not (W / "shapes").exists():
            m.footprints()
    ref = cats.operating()
    url = cats.ut.IRS.replace("_ut.", "_id.")
    resp = b.rb.checked(url, timeout=50)
    resp.raise_for_status()
    irs = list(csv.DictReader(io.StringIO(resp.content.decode("latin1"))))
    index = cats.exempt_index(irs, ref)
    record = {
        "irs": {
            "url": url,
            "sha256": hashlib.sha256(resp.content).hexdigest(),
            "rows": len(irs),
        },
        "maps": read(W / "pins"),
    }
    for county in ["Idaho", "Blaine"]:
        rows = (
            [(*query(county, objectIds="11800")[0], None)]
            if county == "Idaho"
            else blaine()
        )
        assert len(rows) == (1 if county == "Idaho" else 3)
        geo = {key(v): transform(edge.ll, g) for v, g, l in rows}
        with patch.object(m, "W", W):
            maps = m.operating(geo)
        refs, count = reference(county, next(iter(geo.values())).centroid)
        units = {address(x) for x, _ in refs if address(x)}
        people = {person(x) for x, _ in refs if person(x)}
        out = {}
        for v, g, l in rows:
            k = key(v)
            unit = address(v)
            hits = [
                kind
                for kind, idx in index.items()
                if cats.matches(idx, person(v), unit)
            ]
            match = exact_match(unit, units)
            name = person(v) in people
            operator = bool(set(person(v)) & ref)
            matches = [
                types
                for other, types in refs
                if (person(v) and person(v) == person(other))
                or exact_match(unit, {address(other)})
            ]
            types = sorted(set().union(*matches))
            out[k] = {
                "length_m": l,
                "recorded_class": classify(
                    v.get("Owner1") or v.get("ML_OWNR_NM") or ""
                ),
                "map": maps[k],
                "tuple_available": bool(unit),
                "tuple_match": match,
                "name_match": name,
                "operating_name": operator,
                "irs": hits,
                "description_flag": bool(
                    re.search(
                        r"\b(ski|club|resort)\b",
                        v.get("Lgl_Desc1") or v.get("PS_LEGAL_1") or "",
                        re.IGNORECASE,
                    )
                ),
                "zone_available": bool((v.get("Zone_Code") or "").strip()),
                "match_types": types,
                "matched_parcels": len(matches),
                "land": subject_land(
                    types,
                    geo[k],
                    maps[k]["trigger"],
                    operator,
                    club="ski_or_club" in hits,
                ),
            }
            if county == "Blaine":
                out[k].update(
                    high_value=(v["Ttl_MktVal"] or 0) >= 1e6,
                    improved=any(
                        v[t] for t in ["Ttl_ComVal", "Ttl_ResVal", "Ttl_MfdVal"]
                    ),
                )
            print(k, out[k])
        record[county] = {
            "source": m.source(county)[0],
            "features": count,
            "records": len(refs),
            "units": len(units),
            "rows": out,
        }
        save(D / "screen.json", record)


def neighbours():
    v, g = query("Idaho", objectIds="11800")[0]
    root = ring("Idaho", v, g)
    assert len(root) == 2 and not any(x["edge"] for _, _, x in root)
    save(D / "chain.json", [x for _, _, x in root])
    raw = {}
    results = {}
    for v, g, l in blaine():
        k = key(v)
        others = ring("Blaine", v, g)
        results[k] = [x for _, _, x in others]
        print(k, [(x["lot"], x["same"], x["shared_m"]) for _, _, x in others])
        raw[k] = g
    save(D / "neighbours.json", results)
    save(W / "blaine", {k: p.wkb_hex for k, p in raw.items()})


def travel(geo):
    data = b.n.access.build(
        c.Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, sh.geometry.mapping(g)] for k, g in geo.items()])],
    )
    return {k: b.n.travel(data, k) for k in geo}


def measure(geos):
    import hashlib

    jobs = {k: b.n.row(k, g) for k, g in geos.items()}
    save(W / "jobs", jobs)
    c.west.metadata()
    c.native()
    distances = travel(geos)
    for k, g in geos.items():
        d = W / k
        info = read(d / "block.info")
        checks = read(W / (k + ".identity")) if (W / (k + ".identity")).exists() else []
        z, t = a.m.raster(d)
        assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
        assert all(r["different"] == 0 and r["resolution_m"] == 1 for r in checks)
        roads = b.n.roads(g, g.centroid.x)
        assert roads is not None
        result = a.m.nw.measure(d, k, g, z, t, roads)
        print(k, result.get("status"), result.get("return_m"), result.get("gates"))
        assert result["fit"]["floor_m"] == gate.site_fit(g)["floor_m"]
        save(
            W / (k + ".result"),
            {
                "grid": info,
                "checks": checks,
                "lidar": result,
                "getting_there_km": distances[k],
            },
        )


def oregon():
    path = W / "cascades/land/ring--176_203.2510147"
    geo = {
        k: sh.geometry.shape(x["geometry"]) for k, x in read(path)["layouts"].items()
    }
    measure(geo)


def evidence():
    from datetime import datetime

    import snowrecon_access_chain as chain
    import snowrecon_access_rights as rights
    import snowrecon_benewah_dd as dd

    q = sh.from_wkb(read(W / "ID.geo")["11800"]["original"])
    results = {}

    def check(k, url, params=None):
        rec = {"url": url, "checked": datetime.now(timezone.utc).date().isoformat()}  # noqa: UP017 - Python 3.9
        try:
            r = b.rb.checked(url, params=params, timeout=20)
            rec["http"] = r.status_code
            r.raise_for_status()
            if params:
                data = r.json()
                rec["count"] = data.get("count")
                if "error" in data:
                    rec["error"] = data["error"]["code"]
            else:
                rec["parcel_literal"] = "RP38N14E270010A" in r.text.upper()
        except (OSError, ValueError) as e:
            rec["issue"] = type(e).__name__
        print(k, rec)
        results[k] = rec
        save(D / "sources.json", results)

    for k in ["acq", "row", "mvum", "usfs", "IDLline", "IDLpoly", "ITD"]:
        url = ({**rights.MAPS, **chain.MAPS, "ITD": (dd.ITD,)}[k])[0]
        distance = 2000 if k in ["mvum", "usfs", "ITD"] else 0
        check(
            k,
            url + "/query",
            {
                "f": "json",
                "geometry": ",".join(
                    map(str, transform(edge.ll, q.buffer(distance)).bounds)
                ),
                "inSR": 4326,
                "geometryType": "esriGeometryEnvelope",
                "returnCountOnly": "true",
                "where": "1=1",
            },
        )
    for k, url in {
        "GLO": "https://glorecords.blm.gov/s/advanced-search",
        "forest": "https://www.fs.usda.gov/r01/nezperce-clearwater/projects",
        "winter": "https://511.idaho.gov/",
        "county": "https://idahocounty.org/planb/road-department/",
        "trust": "https://www.idaholandtrusts.org/",
        "forest_map": "https://www.tpl.org/our-work/our-land",
        "sale": "https://www.landwatch.com/idaho-land-for-sale/idaho-county",
        "listings": "https://www.land.com/Idaho-County-ID/all-land/",
        "nordic": "https://www.fs.usda.gov/r01/nezperce-clearwater/recreation/lolo-pass-visitor-center",
        "zoning": "https://idahocounty.org/planb/planning-and-zoning/",
    }.items():
        check(k, url)


def idaho():
    assert not any(
        r["same"] and r["edge"]
        for rows in read(D / "neighbours.json").values()
        for r in rows
    )
    raw = {k: sh.from_wkb(v) for k, v in read(W / "blaine").items()}
    geo = clip(raw)
    save(
        D / "boundaries.json",
        {
            k: {
                "sources": read(W / "ID.work" / (k + ".land"))["sources"],
                "original_m2": raw[k].area,
                "usable_m2": p.area,
                "other_m2": [
                    q.area
                    for q in sh.get_parts(
                        sh.from_wkb(read(W / "ID.work" / (k + ".land"))["private"])
                    )
                    if not p.equals(q)
                ],
            }
            for k, p in geo.items()
        },
    )
    print(read(D / "boundaries.json"))
    measure({k: transform(edge.ll, p) for k, p in geo.items() if p.area})


def extra():
    import fiona
    import snowrecon_access_rights as rights

    _v, q = query("Idaho", objectIds="11800")[0]
    data = {}
    base = "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/Forest_Legacy_Completed_"
    for k, url in [
        ("tract", base + "Tract/FeatureServer/1"),
        ("project", base + "Project/FeatureServer/0"),
        ("row", rights.MAPS["row"][0]),
    ]:
        r = b.rb.checked(
            url + "/query",
            params={
                "geometry": ",".join(map(str, transform(edge.ll, q).bounds)),
                "geometryType": "esriGeometryEnvelope",
                "inSR": 4326,
                "where": "1=1",
                "outFields": "BLM_PROD,CSE_DISP" if k == "row" else "OBJECTID",
                "f": "geojson",
                "outSR": 4326,
            },
            timeout=30,
        ).json()
        print(k, r.keys())
        data[k] = {
            "url": url,
            "records": [
                dict(
                    overlap_m2=transform(
                        edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"]))
                    )
                    .intersection(q)
                    .area,
                    **(f["properties"] if k == "row" else {}),
                )
                for f in r["features"]
            ],
        }
    with fiona.open("zip://" + str(b.n.w.CACHE / "tl_2025_16049_roads.zip")) as src:
        roads = {}
        for f in src.filter(bbox=transform(edge.ll, q.buffer(15000)).bounds):
            g = transform(b.n.w.projector(-114.68)[0], sh.geometry.shape(f.geometry))
            road = f.properties["MTFCC"]
            if road in ("S1100", "S1200", "S1400"):
                roads[road] = min(
                    roads.get(road, float("inf")),
                    g.distance(
                        transform(b.n.w.projector(-114.68)[0], transform(edge.ll, q))
                    ),
                )
        data["TIGER"] = roads
    save(D / "extra.json", data)
    print(data)


def matched():
    """Distinguish Nordic line crossings from ski area polygon evidence."""
    from collections import Counter

    v, q = query("Idaho", objectIds="11800")[0]
    fwd, inv, _ = b.n.w.projector(-114.68)
    p = transform(fwd, transform(edge.ll, q))
    counts = Counter()
    hits = {}
    for d in read(W / "shapes"):
        g = sh.from_wkb(d["g"])
        if g.distance(transform(edge.ll, q).centroid) > 2:
            continue
        geo = transform(fwd, g)
        if geo.distance(p.centroid) > 100000:
            continue
        if transform(edge.xy, g).distance(q) > 16000:
            continue
        if d["kind"] != "ski_areas":
            geo = geo.buffer(25)
        for r, y in around("Idaho", transform(edge.xy, transform(inv, geo))):
            if address(v) != address(r) or not transform(
                fwd, transform(edge.ll, y)
            ).intersects(geo):
                continue
            hits.setdefault(key(r), set()).add(d["kind"])
    for kinds in hits.values():
        counts["+".join(sorted(kinds))] += 1
    save(D / "match-types.json", counts)
    print(counts)


def areas():
    """Named public ski areas only. Preserve unnamed Nordic features separately."""
    path = next((c.Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    subjects = {}
    subjects["RP38N14E270010A"] = transform(
        edge.ll, sh.from_wkb(read(W / "ID.work/11800.land")["private"])
    )
    subjects.update(
        {k: transform(edge.ll, sh.from_wkb(g)) for k, g in read(W / "blaine").items()}
    )
    result = {k: {} for k in subjects}
    with path.open("rb") as stream:
        for line in stream:
            if not line.startswith(b'{"geometry"'):
                continue
            f = json.loads(line.strip().rstrip(b","))
            v = f["properties"]
            if v["status"] != "operating" or v.get("name") not in {
                "Sun Valley - Dollar Mountain",
                "Sun Valley - Bald Mountain",
                "Montana Snowbowl",
                "Lost Trail",
                "Bald Mountain Ski Area",
                "Chief Joseph Pass",
                "Lake Como",
            }:
                continue
            g = sh.geometry.shape(f["geometry"])
            for k, p in subjects.items():
                if g.distance(p) > 2:
                    continue
                proj = b.n.w.projector(p.centroid.x)[0]
                result[k][v["name"]] = {
                    "geometry": g.geom_type,
                    "gap_m": transform(proj, p).distance(transform(proj, g)),
                }
    save(D / "areas.json", result)


def decision(l, land, layers):
    g = l["gates"]
    inputs = {
        "road_m": l["road_m"],
        "steep_sustained": bool(g["steep"]["value"]),
        "return_15_25_m": l["return_m"],
        "transport": bool(g["transport"]["value"]),
        "models": {gate.us.CFG["active"]: {"days_without_refill": l["days"]}},
        "vert_above_floor_m": g["floor"]["value"],
        "ski_ac_above_floor": g["floor"]["ski_ac"],
        "drop": g["vertical"]["value"],
    }
    assert gate.us.evaluate(inputs)["gates"] == g
    return gate.decision(
        inputs,
        l["fit"],
        native_verified=l["missing"] == 0,
        lots=[layers],
        cat_clear=l["routes"]["cat"]["clear"],
        descent_clear=l["routes"]["return"]["clear"],
        land=land,
    )


def publish():
    screen = read(D / "screen.json")
    cards = {}
    for path in sorted(W.glob("*.result")):
        k = path.stem
        v = read(path)
        if k.startswith("RP"):
            county = "Blaine"
            t = screen[county]["rows"][k]
            layers = read(D / "boundaries.json")[k]["sources"]
        else:
            county = "Klamath"
            rec = read(D / "klamath.json")["lots"][k]
            layers = rec["layers"]
            t = {
                "recorded_class": "unknown",
                "map": rec["map"],
                "land": gate.EXCLUDED if rec["map"]["trigger"] else "unresolved",
            }
        cards[k] = dict(
            v,
            county=county,
            rule10=t,
            land=t["land"],
            outcome=decision(v["lidar"], t["land"], layers),
        )
    parent = read(c.DOC / "report.json")["ID-FF7261B1E60DF8E8"]
    k = parent["lots"][0]
    t = {**parent["rule10"][0], **screen["Idaho"]["rows"][k]}
    cards[k] = {
        "county": "Idaho",
        "land": t["land"],
        "rule10": t,
        "outcome": "discretion_final",
        "lidar": parent["lidar"],
        "getting_there_km": parent["getting_there_km"],
    }
    for row in cards.values():
        row["rule7"] = {
            "deed": "unknown",
            "easement": "unknown",
            "winter": "unknown",
            "sale": "unknown",
        }
    save(
        D / "report.json",
        dict(
            sorted(
                cards.items(),
                key=lambda x: (
                    x[1]["land"] == gate.EXCLUDED,
                    x[1]["land"] == "operating land review",
                    -x[1]["lidar"]["return_m"],
                ),
            )
        ),
    )
    log = [
        json.loads(line) for line in (W / "cascades/land/log").read_text().splitlines()
    ]
    free = [
        int(x)
        for file in [W / "disk", W.parent / "cal/disk", W.parent / "cal/coarse/disk"]
        for x in file.read_text().splitlines()
    ]
    free.extend(x[k] for x in log for k in ("before", "after"))
    meters = [
        read(D / "calibration.json")["meter"],
        int((W / "bytes").read_text()),
        sum(x["bytes"] for x in log),
    ]
    assert sum(meters) < 2**31 and min(free) >= 5 * 2**30
    save(
        D / "run.json",
        {
            "module": c.PIN,
            "sha256": c.SHA,
            "meters": meters,
            "bytes": sum(meters),
            "free_bytes": free,
        },
    )


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "controls":
        c.DOC = D
        c.controls()
    else:
        c.init()
        c.configure()
        {
            fn.__name__: fn
            for fn in (
                root,
                gap,
                screen,
                neighbours,
                evidence,
                extra,
                matched,
                areas,
                idaho,
                oregon,
                publish,
            )
        }[sys.argv[1]]()
