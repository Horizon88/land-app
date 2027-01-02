"""Carbon County evidence. Compare recorded tuples in memory only."""

import json
import sys
from pathlib import Path

import snowrecon_carbon86 as c
import snowrecon_provenance115 as native
from snowrecon_carbon83 import COUNTY, LOTS, NCED, PAIR, projected
from snowrecon_provenance115 import W, data, prev, q, read, save, sh

D = native.D.parent / "carbon116"


def old(k):
    return read(c.OUT / (k + ".json"))


def api(url, params):
    a = native.reader()
    result = a.request(url, params)
    assert "error" not in result
    return result


def query(url, fields, bounds=None, where="1=1"):
    params = {
        "f": "geojson",
        "outFields": fields,
        "where": where,
        "outSR": 4326,
        "geometryPrecision": 9,
    }
    if bounds:
        params.update(
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
    x = api(url + "/query", params)
    assert not x.get("properties", {}).get("exceededTransferLimit")
    return [
        (r["properties"], sh.make_valid(sh.geometry.shape(r["geometry"])))
        for r in x["features"]
        if r.get("geometry")
    ]


def county_id(r):
    return (
        c.edge.ob.normalize(r["name"]),
        c.edge.ob.normalize(r["address"]),
        c.edge.ob.normalize(r["addresscsz"]),
        str(r["zip"] or "").strip(),
    )


def block():
    import snowrecon_us72 as cats

    names = cats.operating()
    fields = "pidn,name,address,addresscsz,zip,total_imps,total_val"
    pairs = [query(COUNTY, fields, where=f"pidn='{i}'") for i in LOTS]
    assert all(len(r) == 1 for r in pairs)
    records = [x[0] for x in pairs]
    who = county_id(records[0][0])
    assert all(who) and all(county_id(r) == who for r, g in records)
    assert who[0] not in names
    state = [
        query(c.base.URL, c.base.FIELDS, where=f"parcelnb='{i}'")[0][0] for i in LOTS
    ]
    target = c.identity(state[0])
    assert all(target) and target == c.identity(state[1]) and not set(target[0]) & names
    geos = [g for r, g in records]
    save(W / "Carbon.poly", [sh.geometry.mapping(g) for g in geos])
    flags = [
        {
            "improved": r["total_imps"] > 0,
            "high": r["total_val"] >= 1000000,
            "county_state_entity": who[0] in c.identity(v)[0],
        }
        for (r, g), v in zip(records, state)
    ]
    labels = dict(zip(LOTS, ["A", "B"]))
    contacts = []
    group = {}
    for i, (r, g) in enumerate(records):
        p = projected(g)
        bounds = c.transform(c.edge.ll, p.buffer(6)).bounds
        for rec, other in query(COUNTY, fields, bounds):
            k = rec["pidn"]
            if k == LOTS[i]:
                continue
            h = projected(other)
            gap = p.distance(h)
            if gap > 5:
                continue
            edge = p.boundary.intersection(h.boundary).length
            if county_id(rec) == who:
                group[k] = other
            contacts.append(
                {
                    "anchor": labels[LOTS[i]],
                    "lot": labels.setdefault(k, "N" + str(len(labels) - 1)),
                    "gap_m": gap,
                    "edge_m": edge,
                    "overlap_m2": p.intersection(h).area,
                    "same": county_id(rec) == who,
                    "entity": county_id(rec)[0] == who[0],
                    "mail": county_id(rec)[1:] == who[1:],
                    "improved": None
                    if rec["total_imps"] is None
                    else rec["total_imps"] > 0,
                    "high": None
                    if rec["total_val"] is None
                    else rec["total_val"] >= 1e6,
                }
            )
    assert len(group) == 4
    save(W / "polys", {labels[k]: sh.geometry.mapping(g) for k, g in group.items()})
    for k, g in group.items():
        if k in LOTS:
            continue
        anchor = labels[k]
        p = projected(g)
        for rec, other in query(
            COUNTY, fields, c.transform(c.edge.ll, p.buffer(6)).bounds
        ):
            j = rec["pidn"]
            if k == j:
                continue
            h = projected(other)
            if p.distance(h) > 5:
                continue
            contacts.append(
                {
                    "anchor": anchor,
                    "lot": labels.setdefault(j, "N" + str(len(labels) - 1)),
                    "gap_m": p.distance(h),
                    "edge_m": p.boundary.intersection(h.boundary).length,
                    "overlap_m2": p.intersection(h).area,
                    "same": county_id(rec) == who,
                    "entity": county_id(rec)[0] == who[0],
                    "mail": county_id(rec)[1:] == who[1:],
                    "improved": None
                    if rec["total_imps"] is None
                    else rec["total_imps"] > 0,
                    "high": None
                    if rec["total_val"] is None
                    else rec["total_val"] >= 1e6,
                }
            )
    save(
        W / "block",
        {
            "flags": flags,
            "contacts": contacts,
            "county_same": True,
            "state_same": True,
            "direct_operating": False,
        },
    )
    print(len(contacts), flush=True)


def search():
    for k, term in [
        ("permits", '"ski" AND "Wyoming" AND "special use"'),
        ("county", "orgid:qEJ3hgR2R81AFChw"),
        ("wy", '"Wyoming" AND "conservation easements"'),
    ]:
        if (W / k).exists():
            continue
        d = api(
            "https://www.arcgis.com/sharing/rest/search",
            {"f": "json", "q": term + ' type:"Feature Service"', "num": 100},
        )
        rows = [(v["title"], v.get("url")) for v in d["results"]]
        save(W / k, rows)
        print(k, len(rows), flush=True)


def permit_catalog():
    terms = [
        '"special use" AND "ski" AND "boundary"',
        '"Medicine Bow" AND "special use"',
        '"Snowy Range Ski"',
        'owner:USFSEnterprise AND "special use"',
    ]
    results = {}
    for term in terms:
        result = api(
            "https://www.arcgis.com/sharing/rest/search",
            {"f": "json", "q": term + ' type:"Feature Service"', "num": 100},
        )
        results[term] = [[v["title"], v.get("url")] for v in result["results"]]
        assert len(results[term]) == result["total"]
        print(term, result["total"], [v[0] for v in results[term]][:15])
    save(W / "permit_catalog", results)


def permits():
    found = []
    bounds = sh.union_all([shapes()["A"], shapes()["B"]]).bounds
    catalog = read(W / "permit_catalog")['"special use" AND "ski" AND "boundary"']
    wanted = {
        "SUP Boundary",
        "Ski_Area_Special_Use_Permit_Boundary",
        "RLM Special User Permit Boundary",
    }
    for title, url in catalog:
        if title not in wanted:
            continue
        service = api(url, {"f": "json"})
        for layer in service["layers"]:
            path = url + "/" + str(layer["id"])
            hits = api(
                path + "/query",
                {
                    "f": "json",
                    "where": "1=1",
                    "returnCountOnly": "true",
                    "geometry": ",".join(map(str, bounds)),
                    "geometryType": "esriGeometryEnvelope",
                    "inSR": 4326,
                    "spatialRel": "esriSpatialRelIntersects",
                },
            )
            found.append(
                {"title": title, "layer": path, "envelope_hits": hits["count"]}
            )
            print(title, hits["count"], flush=True)
    assert {r["title"] for r in found} == wanted
    save(W / "permit_hits", found)


def shapes():
    return {k: sh.geometry.shape(v) for k, v in read(W / "polys").items()}


def maps():
    c.W = W
    c.shape = lambda k: sh.union_all([shapes()[i] for i in ("A", "B")])
    c.footprints()


def lidar():
    native.acquire(lambda: {"Carbon": native.carbon()})


def affiliation():
    fields = "name,address,addresscsz,zip"
    subject = county_id(query(COUNTY, fields, where=f"pidn='{LOTS[0]}'")[0][0])
    current = []
    for op, prior in zip(read(W / "ops_geo"), old("screen")["areas"]):
        g = sh.geometry.shape(op["geometry"])
        assert op["lines"] == prior["lines"]
        rows = [
            county_id(a)
            for a, h in query(COUNTY, fields, g.buffer(0.0001).bounds)
            if g.intersects(h)
        ]
        current.append(
            {
                "lines": op["lines"],
                "distance_m": [
                    projected(g).distance(projected(shapes()[i])) for i in ["A", "B"]
                ],
                "snowy_range": prior["snowy_range"],
                "county_hits": len(rows),
                "usable": sum(all(r) for r in rows),
                "entity": sum(t[0] == subject[0] for t in rows),
                "mail": sum(t[1:] == subject[1:] for t in rows),
                "prior": prior["sources"],
            }
        )
    save(W / "affiliation", current)
    print(
        "affiliation",
        len(current),
        sum(t["mail"] + t["entity"] for t in current),
        flush=True,
    )


def layers():
    bounds = sh.union_all(list(shapes().values())).envelope.buffer(0.001).bounds
    for k, url, fields, where in [
        (
            "sma",
            c.base.v.h.SMA,
            "ADMIN_AGENCY_CODE",
            "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')",
        ),
        ("nced", NCED, "eholdtype,owntype,purpose,pubaccess,duration,year_est", "1=1"),
        ("roads", c.ROAD, "control", "control='County Road'"),
    ]:
        if (W / k).exists():
            continue
        if k == "roads":
            bounds = c.transform(
                c.edge.ll, projected(shapes()["A"]).buffer(6500)
            ).bounds
        rows = query(url, fields, bounds, where)
        print(k, len(rows), flush=True)
        save(W / k, [[a, sh.geometry.mapping(g)] for a, g in rows])


def wy_service(n):
    title = {0: "Easements_2019", 2: "TNC Lands Wyoming Public Layer 26"}[n]
    return next(url for name, url in read(W / "wy") if name == title)


def services():
    for n in (0, 2):
        url = wy_service(n)
        d = api(url, {"f": "json"})
        print(n, [(v["id"], v["name"]) for v in d["layers"]][:4], flush=True)
        for v in d["layers"][:2]:
            s = url + "/" + str(v["id"])
            info = api(s, {"f": "json"})
            save(
                W / ("schema" + str(n) + "-" + str(v["id"])),
                {
                    "fields": [f["name"] for f in info["fields"]],
                    "extent": info.get("extent"),
                },
            )


def measure():
    from unittest.mock import patch

    with (
        patch.object(native, "frames", return_value={}),
        patch.object(native, "extra", return_value={"Carbon": native.carbon()}),
    ):
        native.verify()
    for key in ("Carbon", "CarbonPair"):
        if (W / (key + ".route")).exists():
            continue
        sw, win, geo, fit, digest = native.window(key)
        assert digest == read(W / "Carbon.verified")["sha256"]
        z, tr, job, _p, inv = win
        sweep = prev.sweep(sw, key, geo, fit, {}, z, tr)
        t = q.mt.terrain(win, sweep)
        b = sweep["best"]
        assert b["start_m"] >= fit["floor_m"]
        oldrow = next(r for r in data("provenance115/ledger") if r["site"] == key)
        assert (
            t["return_m"] == oldrow["figures"]["return_m"]
            and t["road_m"] == oldrow["figures"]["road_m"]
        )
        assert sweep["sha256"] == oldrow["sha256"]
        routes = q.paths(win, sweep)
        assert routes["clear"] == {"cat": True, "descent": True}
        f = prev.m.f.n.w.projector(job["lon"])[0]
        end = sh.Point(f(*b["bottom"]))
        roads = prev.m.f.n.roads(geo, job["lon"])
        gap = sh.shortest_line(end, roads)
        assert abs(gap.length - t["road_m"]) < 1e-6
        save(
            W / (key + ".route"),
            {
                "terrain": t,
                "fit": fit,
                "sha256": sweep["sha256"],
                "start_m": b["start_m"],
                "margin_m": b["start_m"] - fit["floor_m"],
                "stops": sweep["endpoints"],
                "above_within": sweep["above_within"],
                "routes": routes,
                "gap": sh.geometry.mapping(c.transform(inv, gap)),
            },
        )
        print(key, t, flush=True)


def sale():
    import snowrecon_sale_title as s

    sites = [
        {
            "id": k,
            "state": "WY",
            "lots": k.split("+"),
            "geometry": sh.geometry.mapping(
                sh.union_all([shapes()[j] for j in ("A", "B")][: len(k.split("+"))])
            ),
        }
        for k in [LOTS[0], PAIR]
    ]
    sources, matched = s.sales(sites)
    save(
        W / "sale",
        [
            {
                "date": v["checked_on"],
                "sources": len(sources),
                "inside": v["listed_count"],
                "within250": len(v["matches"]),
                "status": "unknown",
            }
            for v in matched.values()
        ],
    )


def conservation():
    for n, fields in [
        (0, "FEE_ESMNT"),
        (2, "PUB_ACCESS,OTHINTTYPE,OTHINTORGTYPE,DESIGNAT"),
    ]:
        url = wy_service(n) + "/0"
        rows = query(url, fields, sh.union_all(list(shapes().values())).bounds)
        print(n, len(rows), [r for r, g in rows][:3])
        save(W / f"wy{n}", [[r, sh.geometry.mapping(g)] for r, g in rows])


def masks():
    lots = {k: projected(g) for k, g in shapes().items()}
    archive = c.edge.mt.CACHE / "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    path = f"/vsizip/{archive}/PADUS4_0_StateWY.gdb"
    pad = {}
    for name, _ in c.edge.pyogrio.list_layers(path):
        if not name.startswith(("PADUS4_0Fee_", "PADUS4_0Easement_")):
            continue
        meta, _, raw, cols = c.edge.pyogrio.raw.read(
            path,
            layer=name,
            columns=["Own_Type"],
            bbox=sh.union_all(list(lots.values())).bounds,
        )
        from pyproj import CRS

        assert CRS(meta["crs"]).to_epsg() == 5070
        fee = "Fee" in name
        pad["fee" if fee else "PAD-US"] = sh.union_all(
            [
                g
                for g, v in zip(sh.make_valid(sh.from_wkb(raw)), cols[0])
                if not fee or v != "PVT"
            ]
        )
    for k in ["sma", "nced", "wy0", "wy2", "roads"]:
        pad[k] = sh.union_all([projected(sh.geometry.shape(g)) for r, g in read(W / k)])
    return lots, pad


def evidence():
    import itertools

    from snowrecon_field102 import permitted_footprint

    lots, pad = masks()
    public = {k: pad.pop(k) for k in ("fee", "sma")}
    roads = pad.pop("roads")
    kept = {}
    table = {}
    for k, g in lots.items():
        kept[k], details = permitted_footprint(g, public)
        table[k] = {
            "public": details,
            "original_m2": g.area,
            "retained_m2": kept[k].area,
            "easements": {
                n: {
                    "area_m2": g.intersection(h).area,
                    "boundary_m": g.boundary.intersection(h).length,
                }
                for n, h in pad.items()
            },
        }

    layouts = []
    for i in range(4):
        for extra in itertools.combinations(["B", "N1", "N2"], i):
            keys = ("A",) + extra
            layout = sh.union_all([kept[k] for k in keys])
            fit = q.scan.gate.site_fit(c.transform(c.edge.ll, layout))
            print(keys, fit["n"], fit["r2"], layout.geom_type)
            layouts.append(
                {
                    "lots": "+".join(keys),
                    "parts": len(sh.get_parts(layout)),
                    "n": fit["n"],
                    "r2": fit["r2"],
                    "floor_m": fit.get("floor_m"),
                    "status": "native replay"
                    if fit.get("floor_m")
                    else "insufficient stations",
                }
            )
    from pyproj import Transformer

    f = Transformer.from_crs(4326, 32613, always_xy=True).transform
    u = Transformer.from_crs(5070, 32613, always_xy=True).transform
    rows = []
    for i, key in enumerate(("Carbon", "CarbonPair")):
        r = read(W / (key + ".route"))
        paths = {
            k: sh.LineString(v["polyline"]) for k, v in r["routes"].pop("paths").items()
        }
        paths["connector"] = sh.geometry.shape(r.pop("gap"))
        r["lines"] = {}
        for name, line in paths.items():
            p = c.transform(f, line)

            def length(g, p=p):
                return p.intersection(c.transform(u, g)).length

            r["lines"][name] = {
                "length_m": p.length,
                "lots_m": {k: length(v) for k, v in lots.items()},
                "outside_AB_m": p.difference(
                    c.transform(u, lots["A"].union(lots["B"]))
                ).length,
                "easements_m": {k: length(v) for k, v in pad.items()},
                "county_road_gap_m": p.distance(c.transform(u, roads)),
                "public_m": {k: length(v) for k, v in public.items()},
            }

        r.update(
            lots=["A", "A+B"][i],
            sale=read(W / "sale")[i],
            travel_km=old("access")["travel_km"][[LOTS[0], PAIR][i]],
            status="unresolved",
        )
        rows.append(r)
    save(W / "evidence", {"lots": table, "layouts": layouts, "replays": rows})


def carbon():
    x = read(W / "evidence")
    screen = old("screen")
    lots = screen["lots"]
    for k, lot in zip(["A", "B"], LOTS):
        x["lots"][k]["assessment"] = {
            n: lots[lot][n]
            for n in [
                "positive_improvement",
                "absolute",
                "relative_flag",
                "total",
                "improvements",
                "building_m2",
                "zoning",
                "class_code",
                "density_ratio",
            ]
        }
        assert not lots[lot]["irs"]
    road = old("road")
    x.update(
        date=screen["date"],
        block=read(W / "block"),
        native=read(W / "Carbon.verified"),
        rule10={
            "areas": read(W / "affiliation"),
            "irs": screen["codes"],
            "permit_search": len(read(W / "permits")),
            "permit_candidates": read(W / "permit_hits"),
            "county_services": len(read(W / "county")),
            "indirect": "unresolved",
            "plats": "unknown",
            "permits": "unknown",
        },
        rule7={
            "classification": native.src("snowrecon_us_interior80/land")["lots"][LOTS[0]][
                "classification"
            ],
            "terms": "terms_unknown (NCED, PAD-US, Wyoming layers, county GIS)",
            "nced": read(W / "nced")[0][0],
            "pad": old("classes")["pad"],
            "wy0": read(W / "wy0")[0][0],
            "wy2": read(W / "wy2")[0][0],
            "mlrs_m2": [
                old("sale")[i]["mlrs"]["intersection_m2"] for i in [LOTS[0], PAIR]
            ],
            "deed": "unknown",
            "exchange": "unknown",
            "road_of_record": "unknown",
            "winter": "unknown",
            "approach": {
                k: road[k]
                for k in ["county_gap_m", "to_county_m", "length_m", "agency_m"]
            },
        },
    )
    x["sources"] = {
        "wy0": wy_service(0),
        "wy2": wy_service(2),
        "nced": NCED,
        "county": COUNTY,
        "roads": c.ROAD,
        "sma": c.base.v.h.SMA,
    }
    save(D / "carbon.json", x)


def oregon():
    import snowrecon_residual114 as r

    assert native.reader() is r.prior.reader()
    r.oregon()


def publish():
    assert json.loads((W / "cal.log").read_text().splitlines()[-1]) == native.src(
        "s2p90/control"
    )
    native.controls()
    carbon()
    rows = []
    for i, x in enumerate(
        list(read(Path("data/snowrecon_us_warners96/layouts.json")).values())[10:22],
        11,
    ):
        log = read(W / "or" / f"tnm{i}")
        assert log["host"] == "tnmaccess.nationalmap.gov"
        known = {t["url"] for t in x["usgs"]["tiles"]}
        assert not x["controls_pass"]
        http = log.get("http")
        if http == 200:
            urls = {t["downloadURL"] for t in log["response"]["items"]}
            assert urls == known and x["usgs"]["missing"] > 0
            reason = "Unchanged USGS product. No new native coverage."
        else:
            assert http == 504 or log["response"]["error"] in (
                "SSLError",
                "ReadTimeout",
            )
            reason = "Catalog unavailable. Coverage unknown."
        rows.append(
            {
                "rank": i,
                "utc": log["utc"],
                "http": http or log["response"]["error"],
                "status": "pending lidar",
                "reason": reason,
                "previous_missing": x["usgs"]["missing"],
                "required": x["usgs"]["required"],
                "travel": x["getting_there_km"],
                "controls_pass": False,
            }
        )
    save(D / "oregon.json", rows)
    logs = native.reader().records()
    assert sum(r["host"] == "tnmaccess.nationalmap.gov" for r in logs) == 12
    save(
        D / "audit.json",
        {
            "bytes": sum(r["bytes"] for r in logs),
            "minimum_free": min(r["before"] for r in logs),
            "requests": len(logs),
            "pin": prev.PIN,
            "calibration": "s2p90/control",
            "sg_start_m": read(W / "sg"),
        },
    )


if __name__ == "__main__":
    for step in sys.argv[1:]:
        actions = {
            f.__name__: f
            for f in (
                block,
                search,
                maps,
                affiliation,
                permit_catalog,
                permits,
                services,
                conservation,
                layers,
                sale,
                lidar,
                measure,
                evidence,
                oregon,
                publish,
            )
        }
        actions[step]()
