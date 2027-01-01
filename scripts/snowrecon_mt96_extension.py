"""Reach from the actual upper lot rather than assuming the original corner is necessary."""

from snowrecon_mt96 import (
    D,
    W,
    ids,
    stage,
    links,
    save,
    read,
    f,
    sh,
    transform,
    edge,
    b,
    base,
    c,
    r,
    query,
)
import sys

extra = "06060208101010000"


def inventory():
    folder = stage("extra")
    ring = base.ring
    v = query(
        "DNRC upper parcel",
        c.url,
        f="geojson",
        where="PARCELID='" + ids[-1] + "'",
        outFields="PARCELID",
        outSR=4326,
        geometryPrecision=9,
    )
    ring(ids[-1], dict(geometry=v["features"][0]["geometry"]))
    data = read(folder / ("ring" + ids[-1]))
    print(data["records"].keys(), flush=True)
    save(D / "upper-neighbours.json", data["links"])
    save(
        D / "upper-polygons.json",
        {i: x["geometry"] for i, x in data["records"].items()},
    )


def layers():
    folder = stage("extra")
    geo = {
        i: c.geometry(dict(geometry=g))
        for i, g in read(D / "upper-polygons.json").items()
        if i not in links
    }
    area = sh.union_all(list(geo.values())).envelope.buffer(10).envelope
    bounds = transform(edge.ll, area).bounds
    masks = {}
    meta, _, g, cols = edge.pyogrio.raw.read(
        f"/vsizip/{edge.mt.CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Own_Type"],
        bbox=area.bounds,
    )
    masks["pad"] = sh.union_all(sh.make_valid(sh.from_wkb(g[cols[0] != "PVT"])))
    with edge.fiona.open(
        "zip://" + str(edge.mt.CACHE / "tl_2025_us_aiannh.zip")
    ) as src:
        masks["tribal"] = sh.union_all(
            [
                transform(edge.xy, sh.geometry.shape(v.geometry))
                for v in src.filter(bbox=bounds)
            ]
        )
    masks["state"] = sh.union_all(
        [
            transform(edge.xy, g)
            for g, z in r.spatial("state", base.a.b.STATE, "OBJECTID", bounds)
        ]
    )
    url = base.u.SMA + "/query"
    nums = query(
        "SMA public",
        url,
        geometry=",".join(map(str, area.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=5070,
        returnIdsOnly="true",
        where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
    )["objectIds"]
    features = []
    for i in nums:
        v = query(
            "SMA geometry",
            url,
            f="geojson",
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            outSR=5070,
            returnZ="false",
            returnM="false",
        )
        features.append(edge.polygon(sh.geometry.shape(v["features"][0]["geometry"])))
    masks["sma"] = sh.union_all(
        [edge.polygon(sh.clip_by_rect(g, *area.bounds)) for g in features]
    )
    rows = {
        i: dict(sources=base.permitted_footprint(p, masks)[1]) for i, p in geo.items()
    }
    save(D / "upper-boundary.json", rows)
    print(rows, flush=True)


def screen():
    from snowrecon_mt96 import native
    import snowrecon_batch104 as batch

    folder = stage("additional")
    batch.W = W
    url, *cols = r.idaho.SOURCE["MT"]
    result = query(
        "Confirm additional parcel",
        url + "/query",
        "POST",
        where="PARCELID IN ('" + extra + "','" + ids[2] + "')",
        returnGeometry="false",
        outFields=",".join(" ".join(cols).split())
        + ",PARCELID,PropType,TotalValue,TotalBuildingValue,Subdivision",
    )
    records = {v["attributes"]["PARCELID"]: v["attributes"] for v in result["features"]}
    pair = r.idaho.identity("MT", records[extra])
    assert all(pair) and pair == r.idaho.identity("MT", records[ids[2]])
    z = records[extra]
    built = z["PropType"] == "Improved Property" or (z["TotalBuildingValue"] or 0) > 0
    high = (z["TotalValue"] or 0) >= 1000000 or (z["TotalBuildingValue"] or 0) >= 500000
    polys = {
        i: c.geometry(dict(geometry=g))
        for i, g in read(D / "upper-polygons.json").items()
    }
    assert not z["Subdivision"]
    inside = any(
        polys[extra].intersection(q).area for label, q in r.idaho.maps() if q.area
    )
    save(
        D / "upper-control.json",
        dict(
            same_full_tuple=True,
            built=built,
            high_value=high,
            subdivision_present=False,
            inside=inside,
        ),
    )
    assert not inside
    boundary = {**read(D / "boundary.json"), **read(D / "upper-boundary.json")}
    assert all(base.a.m.permitted(v["sources"]) for v in boundary.values())
    save(folder / "boundary.json", boundary)
    graph = {
        i: {j for j, x in v.items() if x["reason"] == "same group"}
        for i, v in read(D / "upper-neighbours.json").items()
    }
    out = {}
    shapes = {}
    jobs = {}
    products = max(
        (x["products"] for x in read(D / "options.json").values() if x.get("products")),
        key=len,
    )
    for subset in f.gate.same_owner(graph, dict.fromkeys(graph, 1), [extra]):
        k = "+".join(subset)
        p = sh.union_all([polys[i] for i in subset])
        ll = transform(edge.ll, p)
        shapes[k] = sh.geometry.mapping(ll)
        lines = f.n.roads(ll, ll.centroid.x)
        road = (
            transform(f.n.w.projector(ll.centroid.x)[0], ll).distance(lines)
            if lines is not None
            else None
        )
        fit = b.prev.fit(p)
        x = out[k] = dict(lots=subset, road_m=road, fit=fit, land="unresolved")
        if len(subset) > 3:
            x["reason"] = "outside preferred three-lot comparison"
            continue
        t = x["screen"] = batch.check(p, fit["floor_m"])
        x["reason"] = (
            "below calibrated return"
            if not t["starts"]
            else (
                "no qualifying upper terrain"
                if not t.get("best")
                else (
                    fit["status"]
                    if fit["status"] != "qualified"
                    else (
                        "road unresolved"
                        if road is None
                        else "road beyond 1000 m" if road > 1000 else "queued"
                    )
                )
            )
        )
        if x["reason"] == "queued":
            code = x["grid"] = edge.bid("MT", subset)
            jobs[code] = f.n.row(code, ll)
            save(folder / (code + ".json"), products)
        print(k, x["reason"], road, flush=True)
    save(folder / "jobs", jobs)
    save(folder / "shapes", shapes)
    base.field.travel()
    trips = read(folder / "travel")
    for k, x in out.items():
        x["travel_km"] = trips[k]
    save(folder / "layouts", out)
    if jobs:
        native.D = folder
        native.run()
        out.update(read(folder / "measured"))
    save(D / "upper-options.json", out)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
