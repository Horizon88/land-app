"""Read-only Utah follow-up. Keep identities and mailing units in memory."""

from unittest.mock import patch

import snowrecon_weber_capacity as c
import snowrecon_weber_screen as screen
from snowrecon_weber_capacity import (
    IRON,
    PLOT,
    RICH,
    W57,
    W,
    b,
    mt,
    n,
    prev,
    read,
    save,
    sh,
    transform,
    u,
)

OUT = c.OUT.parent / "ut-follow"


def raw(url, fields, box):
    with patch.object(n.w, "request", u.clean_request):
        return list(n.w.raw(url, fields, box=box))


def unkeyed():
    ids = read(c.OUT / (W57["id"] + ".json"))["unkeyed"]["frontier"]
    base = sh.union_all([p for f, p in b.raw("Weber", ids)])
    hits = [
        (f, p)
        for f, p in raw(
            n.w.URLS["UT-Weber"],
            ["PARCEL_ID", "OBJECTID", "OWN_TYPE"],
            base.buffer(0.0001).bounds,
        )
        if not f["PARCEL_ID"] and p.intersects(base)
    ]
    print(len(hits), flush=True)
    rows = []
    for f, p in hits:
        q = transform(mt.edge.xy, p)
        x = raw(screen.LIR, ["PARCEL_ID", "OBJECTID"], p.buffer(0.00001).bounds)
        joins = [
            {
                "id": v["PARCEL_ID"] or None,
                "objectid": v["OBJECTID"],
                "area_m2": q.intersection(transform(mt.edge.xy, g)).area,
                "equal": p.equals(g),
            }
            for v, g in x
            if g.intersects(p)
        ]
        rows.append(
            {
                "geometry": sh.geometry.mapping(p),
                "objectid": f["OBJECTID"],
                "area_m2": q.area,
                "joins": joins,
            }
        )
    save(W / "blank", rows)


def agency(k, county, ids):
    url = n.w.URLS["UT-" + county]
    pieces = b.raw(county, ids)
    base = sh.union_all([p for f, p in pieces])
    if county == "Rich":
        ids = sorted(
            {
                f["PARCEL_ID"]
                for f, p in raw(url, ["PARCEL_ID"], base.buffer(0.0001).bounds)
                if p.intersects(base)
            }
        )
        pieces = b.raw(county, ids)
    lots = {i: sh.union_all([p for f, p in pieces if f["PARCEL_ID"] == i]) for i in ids}
    assert all(not p.is_empty for p in lots.values())
    save(
        W / k,
        {
            i: {
                "geometry": sh.geometry.mapping(g),
                "private": all(
                    f["OWN_TYPE"] == "Private" for f, p in pieces if f["PARCEL_ID"] == i
                ),
            }
            for i, g in lots.items()
        },
    )
    region = sh.union_all(list(lots.values()))
    u.layer(k, u.dd.top.SMA, "ADMIN_AGENCY_CODE", region)
    state = raw(c.SITLA, ["agency"], region.buffer(0.0003).bounds)
    save(
        W / (k + ".state"),
        [{"code": f["agency"], "geometry": sh.geometry.mapping(p)} for f, p in state],
    )
    print(k, len(lots), mt.Counter(f["agency"] for f, p in state), flush=True)


def audit(k):
    d = read(W / k)
    g = {i: sh.geometry.shape(v.pop("geometry")) for i, v in d.items()}
    p = {i: transform(mt.edge.xy, v) for i, v in g.items()}
    bounds = sh.union_all(list(g.values())).buffer(0.003).bounds

    def union(items):
        return sh.union_all(
            [
                transform(mt.edge.xy, sh.clip_by_rect(sh.geometry.shape(x), *bounds))
                for x in items
            ]
        )

    fee, nf, tribe = b.layers()
    box = sh.union_all(list(p.values())).envelope.buffer(100)
    public = {
        "PAD-US 4.0": mt.edge.clip(fee, box),
        "BLM SMA": union(
            [
                read(W / ("ADMIN_AGENCY_CODE" + i))
                for i, v in read(W / (k + ".ids")).items()
                if v != "PVT"
            ]
        ),
        "UGRC/SITLA": union(
            [f["geometry"] for f in read(W / (k + ".state")) if f["code"] != "Private"]
        ),
    }
    for i, q in p.items():
        cuts = {name: u.stats(q, x) for name, x in public.items()}
        d[i].update(
            cuts=cuts,
            area_m2=q.area,
            tribal=bool(len(tribe.query(q, predicate="intersects"))),
            contacts={
                j: prev.contact(q, t)
                for j, t in p.items()
                if i != j and q.intersects(t)
            },
        )
        d[i]["eligible"] = eligible(d[i])
        print(
            i,
            d[i]["eligible"],
            [round(x["depth_m"], 3) for x in cuts.values()],
            flush=True,
        )
    save(W / (k + ".cuts"), d)
    if k == RICH["id"]:
        pid = RICH["lots"][0]
        q = p[pid]
        trim = mt.edge.polygon(q.difference(sh.union_all(list(public.values()))))
        print("trim", q.area, trim.area, trim.geom_type, flush=True)
        save(
            W / (k + ".geom"),
            {"nf": mt.edge.clip(nf, box).wkb_hex, "lots": {pid: trim.wkb_hex}},
        )
        save(W / (k + ".fit"), read(b.OUT / (k + ".json"))["fit"])
        save(
            W / (k + ".plan"),
            {"layouts": {pid: {"connected": trim.geom_type == "Polygon"}}, "cites": {}},
        )
        b.setup(RICH)
        u.metadata(k)


def eligible(v):
    return (
        v["private"]
        and not v["tribal"]
        and all(
            x["depth_m"] <= 5 and x["status"] != "boundary_review"
            for x in v["cuts"].values()
        )
    )


R = read(OUT / "rank.json")["sites"]
n.w.URLS["UT-Piute"] = n.w.URLS["UT-Weber"].replace("Weber", "Piute")


def county(r):
    return {151: "Weber", 169: "Piute"}.get(r["rank"], "Sevier")


def floors():
    for r in R:
        k = r["id"]
        rec = b.raw(county(r), r["lots"])
        g = {
            i: sh.union_all([p for f, p in rec if f["PARCEL_ID"] == i])
            for i in r["lots"]
        }
        assert all(not p.is_empty for p in g.values())
        save(W / k, {i: {"geometry": sh.geometry.mapping(p)} for i, p in g.items()})
        fit = u.fit(r)
        print(k, fit["n"], fit["r2"], fit["floor_m"], flush=True)
        save(W / (k + ".fit"), fit)


def check151():
    from concurrent.futures import ThreadPoolExecutor

    import snowrecon_honshu_order as osm

    pid = R[2]["lots"][0]
    assert R[2]["rank"] == 151
    with ThreadPoolExecutor(3) as pool:
        groups = list(pool.map(screen.controls, screen.TERMS))
        ids = sorted(set.union(*groups))
        ref = list(pool.map(b.identity, ids))
    name, unit = b.identity(pid)
    assert name and unit
    parcel = sh.union_all([p for f, p in b.raw("Weber", [pid])])
    records = raw(
        screen.LIR,
        ["PARCEL_ID", "SUBDIV_NAME", "HOUSE_CNT", "BLDG_SQFT", "TOTAL_MKT_VALUE"],
        parcel.bounds,
    )
    parts = [f for f, g in records if f["PARCEL_ID"] == pid]
    assert parts
    val = screen.value(pid)
    if val is None:
        val = next(
            (f["TOTAL_MKT_VALUE"] for f in parts if f["TOTAL_MKT_VALUE"] is not None),
            None,
        )
    tree, _ = osm.area_index(osm.extract(osm.CACHE, True))
    local = [
        transform(mt.edge.xy, tree.geometries[i])
        for i in tree.query(parcel.buffer(0.5))
    ]
    q = transform(mt.edge.xy, parcel)
    resorts = sh.union_all(local)
    info = {
        "reference_parcels": len(ids),
        "complete_references": sum(all(x) for x in ref),
        "record_match": any(name == x for x, y in ref),
        "full_unit_match": any(unit == y for x, y in ref),
        "source": screen.BASE,
        "reference_terms": list(screen.TERMS),
        "footprints": osm.URL,
        "snapshot": osm.PIN,
        "overlap_m2": resorts.intersection(q).area,
        "gap_m": q.distance(resorts) if local else None,
        "plat_term": any(
            t.upper() in (v["SUBDIV_NAME"] or "").upper()
            for v in parts
            for t in screen.TERMS
        ),
        "houses": max(v["HOUSE_CNT"] or 0 for v in parts),
        "building_sqft": max(
            (v["BLDG_SQFT"] for v in parts if v["BLDG_SQFT"] is not None), default=None
        ),
        "market_usd": val,
        "high_value": val >= 1000000 if val is not None else None,
    }
    info["status"] = (
        "not a lead: resort or club land"
        if any(
            info[x]
            for x in ("record_match", "full_unit_match", "overlap_m2", "plat_term")
        )
        else "unresolved"
    )
    save(W / "screen", info)


ASSESSOR = "https://maps.webercountyutah.gov/arcgis/rest/services/assessor/Assessed_Values_Map_2026/FeatureServer/0"


def county_join():
    rows = read(W / "blank")
    for v in rows:
        p = sh.geometry.shape(v["geometry"])
        q = transform(mt.edge.xy, p)
        matches = raw(ASSESSOR, ["PARCEL_ID", "OBJECTID"], p.buffer(0.0001).bounds)
        v["assessor"] = [
            {
                "id": f["PARCEL_ID"] or None,
                "objectid": f["OBJECTID"],
                "area_m2": q.intersection(transform(mt.edge.xy, g)).area,
                "equal": p.equals(g),
                "covers_interior": g.covers(p.representative_point()),
            }
            for f, g in matches
            if g.intersects(p)
        ]
    save(W / "joined", rows)


def extend151():
    from concurrent.futures import ThreadPoolExecutor

    k = R[2]["id"]
    d = read(W / k)
    with ThreadPoolExecutor(2) as pool:
        rec = list(pool.map(b.identity, ["230110005", "230110010"]))
    assert rec[0][0] and rec[0][0] == rec[1][0]
    assert rec[0][1] and rec[0][1] == rec[1][1]
    import snowrecon_honshu_order as osm

    tree, _ = osm.area_index(osm.extract(osm.CACHE, True))
    poly = sh.geometry.shape(d["230110010"]["geometry"])
    local = [
        transform(mt.edge.xy, tree.geometries[i]) for i in tree.query(poly.buffer(0.5))
    ]
    q = transform(mt.edge.xy, poly)
    parts = [
        v
        for v, p in raw(
            screen.LIR,
            ["PARCEL_ID", "SUBDIV_NAME", "HOUSE_CNT", "BLDG_SQFT", "TOTAL_MKT_VALUE"],
            poly.bounds,
        )
        if v["PARCEL_ID"] == "230110010"
    ]
    value = screen.value("230110010")
    assert parts
    save(
        W / "additional",
        {
            "id": "230110010",
            "same_unit": True,
            "overlap_m2": q.intersection(sh.union_all(local)).area,
            "market_usd": value,
            "high_value": value >= 1000000 if value is not None else None,
            "houses": max(int(v["HOUSE_CNT"] or 0) for v in parts),
            "plat_term": any(
                t.upper() in (v["SUBDIV_NAME"] or "").upper()
                for v in parts
                for t in screen.TERMS
            ),
        },
    )


def outward():
    from concurrent.futures import ThreadPoolExecutor

    k = R[2]["id"]
    base = read(W / k)
    names = {}
    fee, _nf, tribe = b.layers()
    ref = b.identity("230110005")
    front = ["230110010"]
    for hop in range(2, 5):
        ids = sorted(c.neighbours("Weber", front) - base.keys())
        if not ids:
            break
        current = b.raw("Weber", ids)
        with ThreadPoolExecutor(3) as pool:
            names.update(dict(zip(ids, pool.map(b.identity, ids))))
        more = []
        for i in ids:
            parts = [(v, p) for v, p in current if v["PARCEL_ID"] == i]
            assert parts
            g = sh.union_all([p for f, p in parts])
            q = transform(mt.edge.xy, g)
            cuts = u.stats(q, mt.edge.clip(fee, q.envelope.buffer(100)))
            matching = bool(names[i][0] and names[i][0] == ref[0])
            private = all(f["OWN_TYPE"] == "Private" for f, p in parts)
            base[i] = {
                "geometry": sh.geometry.mapping(g),
                "parts": len(parts),
                "private": private,
                "hop": hop,
                "block": 1 if matching else None,
                "kind": u.dd.classify(names[i][0].upper())
                if names[i][0]
                else "unverified",
                "same_unit": bool(names[i][1] and names[i][1] == ref[1]),
            }
            if (
                matching
                and private
                and cuts["status"] != "boundary_review"
                and not len(tribe.query(q, predicate="intersects"))
            ):
                more.append(i)
        print(hop, ids, more, flush=True)
        if not more:
            break
        front = more
    save(W / "expanded", base)


def prepare_expanded():
    import snowrecon_honshu_order as osm

    r = R[2]
    k = r["id"]
    root = r["lots"][0]
    d = read(W / "expanded")
    plan = read(W / (k + ".plan"))
    tree, _ = osm.area_index(osm.extract(osm.CACHE, True))
    info = read(W / "screen")
    info["houses"] = int(info["houses"])
    checks = {root: info, "230110010": read(W / "additional")}
    for i, v in d.items():
        if i in plan["contacts"] or v["block"] != 1:
            continue
        g = sh.geometry.shape(v["geometry"])
        assert v["same_unit"]
        parts = [
            a
            for a, p in raw(
                screen.LIR,
                [
                    "PARCEL_ID",
                    "SUBDIV_NAME",
                    "HOUSE_CNT",
                    "BLDG_SQFT",
                    "TOTAL_MKT_VALUE",
                ],
                g.bounds,
            )
            if a["PARCEL_ID"] == i
        ]
        value = screen.value(i)
        local = [
            transform(mt.edge.xy, tree.geometries[j]) for j in tree.query(g.buffer(0.5))
        ]
        checks[i] = {
            "same_unit": True,
            "overlap_m2": transform(mt.edge.xy, g)
            .intersection(sh.union_all(local))
            .area,
            "market_usd": value,
            "high_value": value >= 1000000 if value is not None else None,
            "houses": max((int(a["HOUSE_CNT"] or 0) for a in parts), default=None),
            "plat_term": any(
                t.upper() in (a["SUBDIV_NAME"] or "").upper()
                for a in parts
                for t in screen.TERMS
            ),
        }
    save(W / "rule", checks)
    k2 = "expanded-" + k
    save(W / k2, d)
    extra = dict(r, id=k2)
    # Same 1 m tile set as the seed. Reject any uncovered footprint or route buffer.
    save(W / (k2 + ".json"), read(W / (k + ".json")))
    b.prepare(extra)
    p = read(W / (k2 + ".plan"))
    groups = {key: v for key, v in p["layouts"].items() if key not in plan["layouts"]}
    print(groups, flush=True)
    assert all(set(key.split("+")) <= checks.keys() for key in groups)
    save(W / (k2 + ".plan"), dict(p, layouts=groups))
    for v in p["contacts"].values():
        if v.get("hop") and v["block"] is None:
            v["reason"] = "different or unverified block"
    save(W / "fullplan", p)
    assert groups
    footprints()
    measure151()


def sma151():
    d = read(W / "expanded")
    area = sh.union_all([sh.geometry.shape(v["geometry"]) for v in d.values()])
    u.layer("weber", u.dd.top.SMA, "ADMIN_AGENCY_CODE", area)


def verify_blanks():
    rows = read(W / "joined")
    for url, field, ids in [
        (
            screen.LIR,
            "SERIAL_NUM",
            [j["objectid"] for v in rows for j in v["joins"] if j["equal"]],
        ),
        (n.w.URLS["UT-Weber"], "ACCOUNT_NUM", [v["objectid"] for v in rows]),
        (
            ASSESSOR,
            "TaxParcelId",
            [
                j["objectid"]
                for v in rows
                for j in v["assessor"]
                if j["covers_interior"]
            ],
        ),
    ]:
        data = u.clean_request(
            url,
            objectIds=",".join(map(str, ids)),
            outFields=field,
            returnGeometry="false",
            f="json",
        )
        assert len(data["features"]) == len(ids)
        assert all(
            not str(v["attributes"][field] or "").strip(" 0-") for v in data["features"]
        )
    for v in rows:
        assert any(j["equal"] and not j["id"] for j in v["joins"])
        assert [j["id"] for j in v["assessor"] if j["covers_interior"]] == ["0"]
        for j in v["assessor"]:
            if j["id"] == "0":
                j["id"] = None
        v.update(
            id=None,
            block=None,
            reason="UGRC parcel and exact LIR match blank. Assessor parcel field is zero on the interior polygon. No usable secondary key.",
        )
    save(W / "verified", rows)


def rich_status():
    import requests

    fields = [f["name"] for f in u.get(u.dd.RICH_LAYER, f="json").json()["fields"]]
    assert not any("owner" in f.lower() for f in fields)
    try:
        u.get(u.dd.SOURCES["Rich"])
    except requests.RequestException as e:
        save(
            W / "rich_status",
            {
                "source": u.dd.SOURCES["Rich"],
                "status": "pending_retry (search.richcounty.gov)",
                "reason": type(e).__name__,
                "lir": u.dd.RICH_LAYER,
            },
        )
    else:
        raise RuntimeError("Recheck county service before publishing")


def evidence(k):
    v = read(W / (k + ".results"))
    for i, m in v.items():
        assert m["status"] == "measured" and not m["missing_cells"]
        m["traces"] = read(W / (i + ".paths"))
        m.update(
            terrain=m.pop("assessment"),
            assessment="unverified",
            lead=False,
            claim=False,
        )
    return v


def detail(key, v):
    return f"{key} · {v['vertical_m']} m above floor, {v['return_m']} m return ({v['return_m'] - 150:+} m vs 150 m), {v['days']} days. Cat / return steep hits {v['cat_hits']} / {v['return_hits']}. ≥35° share {v['pct_35p']}%, longest run {v['steep_max_run_m']} m, exposure above return {v['exposure']['area_m2']} m²."


def public_sources(county):
    return {
        "ugrc": n.w.URLS["UT-" + county],
        "pad": "PAD-US 4.0 Utah fee",
        "sma": u.dd.top.SMA,
        "sitla": c.SITLA,
    }


def rich():
    k = RICH["id"]
    pid = RICH["lots"][0]
    cuts = read(W / (k + ".cuts"))
    assert not any(eligible(v) for v in cuts.values())
    v = evidence(k)[pid]
    q = mt.geometry(k)[0][pid]
    label = "trimmed_footprint (requires survey)"
    v.update(
        assessment=label,
        area_m2=q.area,
        removed_m2=cuts[pid]["area_m2"] - q.area,
        geometry_5070=sh.geometry.mapping(q),
    )
    lines = [
        "Rich · no eligible whole lot. All seven exceed 5 m on at least one source. County identity check pending (TLS).",
        f"Trimmed footprint · requires survey. Removed {v['removed_m2']} m² across all three layers. {150 - v['return_m']} m short. Comparison only.",
        detail(pid, v),
    ]
    return dict(
        RICH,
        contacts=cuts,
        layouts={},
        trimmed=v,
        fit=read(W / (k + ".fit")),
        high=read(W / (k + ".high")),
        dem=read(W / (k + ".dem")),
        sources=public_sources("Rich"),
        identity=read(W / "rich_status"),
        outcome="no_eligible_whole_lot",
    ), lines


def iron():
    orig = read(c.OUT / (IRON + ".json"))
    cuts = read(W / (IRON + ".cuts"))
    layouts = {}
    for key, v in orig["layouts"].items():
        ids = key.split("+")
        assert all(eligible(cuts[i]) for i in ids)
        layouts[key] = {
            "status": v["status"],
            "assessment": "ownership_unverified",
            "citation": "weber-capacity/" + IRON + ".json#/layouts/" + key,
            "depth_m": {
                name: max(cuts[i]["cuts"][name]["depth_m"] for i in ids)
                for name in cuts[ids[0]]["cuts"]
            },
        }
    return dict(
        u.UT[1],
        contacts=cuts,
        layouts=layouts,
        sources=public_sources("Iron"),
        outcome="ownership_unverified",
    ), [
        "Iron · ownership unverified. No county retry after HTTP 403.",
        "All 17 lots and 46 combinations have 0 m overlap depth on PAD-US, BLM SMA and SITLA. No substitution required. 20 measured, 26 disconnected.",
    ]


def weber():
    prior = read(c.OUT / (PLOT + ".json"))
    key = prior["blocks"]["1"]["layouts"][0]
    v = prior["layouts"][key]
    rows = read(W / "verified")
    lines = [
        "Weber · no qualifying block 1 addition. Block 2 remains excluded under Rule 10.",
        "The blank ID came from the rank 57 search. It represents two polygons. UGRC and LIR have blank IDs and the assessor uses zero. Membership unknown. Neither was added.",
        f"Block 1 stays at {v['days']} days ({3 - v['days']} short), {v['return_m']} m return at floor {prior['fit']['floor_m']} m.",
    ]
    return dict(
        u.UT[0],
        unkeyed=rows,
        origin=W57["id"],
        assessor=ASSESSOR,
        lir=screen.LIR,
        ugrc=n.w.URLS["UT-Weber"],
        days=v["days"],
        return_m=v["return_m"],
        citation="weber-capacity/" + PLOT + ".json#/layouts/" + key,
        outcome="no_same_owner_addition_clears",
    ), lines


def rank151():
    r = R[2]
    k = r["id"]
    extra = "expanded-" + k
    d = read(W / "expanded")
    poly = {i: sh.geometry.shape(v["geometry"]) for i, v in d.items()}
    bounds = sh.union_all(list(poly.values())).buffer(0.01).bounds
    forest = sh.union_all(
        [
            transform(
                mt.edge.xy,
                sh.clip_by_rect(
                    sh.geometry.shape(read(W / ("ADMIN_AGENCY_CODE" + i))), *bounds
                ),
            )
            for i, v in read(W / "weber.ids").items()
            if v == "USFS"
        ]
    )
    plan = read(W / "fullplan")
    contacts = plan["contacts"]
    for i, v in contacts.items():
        q = transform(mt.edge.xy, poly[i])
        v.update(
            sma=u.stats(q, forest),
            sma_forest_gap_m=q.distance(forest),
            contacts={
                j: prev.contact(q, transform(mt.edge.xy, p))
                for j, p in poly.items()
                if i != j and p.intersects(poly[i])
            },
        )
    checks = read(W / "rule")
    operating = read(W / "operating")
    layouts = {**evidence(k), **evidence(extra)}
    assert layouts.keys() == plan["layouts"].keys()
    for key, v in layouts.items():
        assert b.same_block(key, contacts)
        assert all(
            i in checks and contacts[i]["sma"]["depth_m"] == 0 for i in key.split("+")
        )
        v.update(block=1)
    fit = read(W / (k + ".fit"))
    lines = [
        f"US #151 · unverified · R0 floor {fit['floor_m']} m, {fit['n']} stations. Three connected same-record options.",
        f"Rule 10 · no match in 77 complete county references. Nearest mapped operating footprint {min(x['nearest_m'] for x in operating['lots'].values())} m away. Parent control and subdivision restrictions remain unresolved.",
        "Built on · one house recorded per lot. High market values on 230110005 ($1,680,000) and 230110010 ($1,532,930).",
        "Company record. Deed or exchange limits, conservation easements, plowing, legal access and sale status unknown.",
        f"Nearest forest boundary · PAD-US {read(W / (k + '.high'))[r['lots'][0]]['forest_m']} m, BLM SMA {contacts[r['lots'][0]]['sma_forest_gap_m']} m. Neither supplies a high point within 5 m.",
    ]
    lines.extend(detail(i, v) for i, v in layouts.items())
    return dict(
        r,
        fit=fit,
        rule10=checks,
        operating=operating,
        contacts=contacts,
        layouts=layouts,
        outcome="unverified",
        source=n.w.URLS["UT-Weber"],
        sma=u.dd.top.SMA,
        dem={"block-" + i: read(W / (i + ".dem")) for i in [k, extra]},
        high=read(W / (extra + ".high")),
    ), lines


def publish():
    cards = {}
    access = read(n.ROOT / "docs/snowrecon_access.json")
    entries = [weber(), rich(), iron(), rank151()]
    for r in R:
        if r["rank"] == 151:
            continue
        fit = read(W / (r["id"] + ".fit"))
        assert not u.qualified(fit)
        entries.append(
            (
                dict(
                    r,
                    fit=fit,
                    source=n.w.URLS["UT-" + county(r)],
                    outcome="no_r0_floor",
                ),
                [
                    f"US #{r['rank']} · no R0 floor. {fit['n']} stations, R² {fit['r2']}.",
                    "R0 requires at least six stations and R² ≥0.4. Stopped before lidar.",
                ],
            )
        )
    for row, lines in entries:
        k = row["id"]
        save(OUT / (k + ".json"), dict(row, lead=False, travel_km=n.travel(access, k)))
        cards[k] = {"tab": row["tab"], "lines": lines}
    save(OUT / "cards.json", cards)
    save(OUT / "handoff.json", {})
    u.disk_sample()
    samples = [
        int(line.split()[3]) * 1024
        for line in ((W / "start").read_text() + (W / "disk").read_text()).splitlines()
        if line.startswith("/dev/")
    ]
    save(
        OUT / "run.json",
        {
            "start_free": samples[0],
            "minimum_sample": min(samples),
            "end_free": samples[-1],
            "reserved_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
        },
    )


def footprints():
    """Use the same operating polygons and 25 m fallback as UsaD 7d12026f."""
    import hashlib
    import json

    from pyproj import Transformer

    source = "7d12026f7a91306067d5f041a2173b19adf1f2a1"
    pins = {
        "ski_areas": {
            "url": "https://tiles.openskimap.org/geojson/ski_areas.geojson",
            "kept": 11090,
            "dropped": 1321,
            "bytes": 21449022,
            "regional_shapes": 263,
            "sha256": "54df686fe5d9ea271bfcf824dd445fe68347bb2e44afcb41b8ebcb83fd9f4b9d",
        },
        "lifts": {
            "url": "https://tiles.openskimap.org/geojson/lifts.geojson",
            "kept": 31103,
            "dropped": 2430,
            "bytes": 128708657,
            "regional_shapes": 599,
            "sha256": "64de9acd7b46d3d484b28287d8634ff4a33114138926eb472d3694f34d50112f",
        },
        "runs": {
            "url": "https://tiles.openskimap.org/geojson/runs.geojson",
            "kept": 234278,
            "dropped": 0,
            "bytes": 874968593,
            "regional_shapes": 14469,
            "sha256": "bc5a4729e6aa5bbc8f835485b0e5585236c221c0bfa1f4ed75096baa01484754",
        },
    }
    checks = read(W / "rule")
    lots = {
        i: sh.geometry.shape(v["geometry"])
        for i, v in read(W / "expanded").items()
        if i in checks
    }
    project = Transformer.from_crs(4326, 32612, always_xy=True).transform
    extent = sh.union_all(list(lots.values())).buffer(4).envelope
    areas = {}
    shapes = []
    for key in ("ski_areas", "lifts", "runs"):
        pin = pins[key]
        path = W / key
        cache = n.ROOT.home() / ".cache/snowrecon/honshu-retry" / (key + ".geojson")
        if cache.exists() and cache.stat().st_size == pin["bytes"]:
            path = cache
        if not path.exists():
            u.disk_sample()
            with mt.GET(pin["url"], stream=True, timeout=150) as resp:
                resp.raise_for_status()
                with path.open("xb") as f:
                    for chunk in resp.iter_content(2**20):
                        n.guard()
                        n.locked_reserve(len(chunk))
                        f.write(chunk)
        h = hashlib.sha256()
        with path.open("rb") as f:
            for line in f:
                h.update(line)
                if not line.startswith(b'{"geometry"'):
                    continue
                v = json.loads(line.rstrip(b",\r\n"))
                p = v["properties"]
                if p["status"] != "operating":
                    continue
                if key == "ski_areas":
                    areas[p["id"]] = v["geometry"]["type"] in (
                        "Polygon",
                        "MultiPolygon",
                    )
                    if not areas[p["id"]]:
                        continue
                else:
                    links = [a["properties"]["id"] for a in p["skiAreas"]]
                    if links and not any(areas.get(i) is False for i in links):
                        continue
                g = sh.geometry.shape(v["geometry"])
                if extent.intersects(g):
                    q = transform(project, sh.make_valid(sh.force_2d(g)))
                    shapes.append(q if key == "ski_areas" else q.buffer(25))
        print(key, len(shapes), h.hexdigest(), flush=True)
        assert h.hexdigest() == pin["sha256"]
    results = {}
    for i, g in lots.items():
        q = transform(project, g)
        gap = min(q.distance(p) for p in shapes)
        results[i] = {
            "nearest_m": gap,
            "within_5m": gap <= 5,
            "inside": any(
                q.intersection(p).area > 0 for p in shapes if p.intersects(q)
            ),
        }
    save(
        W / "operating",
        {"source": source, "files": pins, "buffer_m": 25, "lots": results},
    )


def measure151():
    checks = read(W / "rule")
    footprints_by_lot = read(W / "operating")["lots"]
    assert checks.keys() == footprints_by_lot.keys()
    assert checks["230110005"]["status"] == "unresolved"
    for i, v in checks.items():
        assert (
            not footprints_by_lot[i]["inside"]
            and not v["plat_term"]
            and not v["overlap_m2"]
        )
    r = R[2]
    b.terrain(r)
    b.terrain(dict(r, id="expanded-" + r["id"]))


def main():
    import subprocess
    import sys

    prev.configure()
    n.guard()
    if sys.argv[1] == "collect":
        W.mkdir(exist_ok=True)
        with (W / "bytes").open("x") as f:
            f.write("0")
        (W / "start").write_text(subprocess.check_output(["df", "-k", "."], text=True))
        prev.pad()
        unkeyed()
        county_join()
        verify_blanks()
        rich_status()
        agency(RICH["id"], "Rich", RICH["lots"])
        agency(IRON, "Iron", list(read(c.OUT / (IRON + ".json"))["contacts"]))
        audit(RICH["id"])
        b.terrain(RICH)
        audit(IRON)
        floors()
        check151()
        fill151()
    elif sys.argv[1] == "publish":
        publish()
    else:
        raise ValueError(sys.argv[1])


def fill151():
    r = R[2]
    k = r["id"]
    assert u.qualified(read(W / (k + ".fit")))
    result = read(W / "screen")
    assert result["complete_references"] == 77 and result["status"] == "unresolved"
    b.ut(k, "Weber", r["lots"])
    b.prepare(r)
    extend151()
    assert not read(W / "additional")["overlap_m2"]
    outward()
    sma151()
    prepare_expanded()


if __name__ == "__main__":
    main()
