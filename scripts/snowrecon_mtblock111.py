"""Walk the touching parcels one subject at a time, comparing full records in memory."""

import json, sys
from snowrecon_mtqueue111 import (
    stage,
    clean,
    base,
    c,
    D,
    W,
    sh,
    read,
    save,
    lookup,
    Q,
    patch,
    layers,
    b,
    transform,
    edge,
    shapes,
    DATA,
)


def neighbours(name="neighbours"):
    stage(name)
    if name == "neighbours":
        cores = Q[49]["lots"]
        polys = shapes("east")
    elif name == "southring":
        cores = Q[3]["lots"]
        polys = shapes("south")
    elif name == "original":
        # Audit the original boundary too, in case a trim hid a neighbour.
        k = read(D / "extra/fits.json")["105"]["added"]
        cores = [Q[51]["lots"][0], k]
        polys = shapes("extra")
        polys[k] = c.geometry(dict(geometry=read(D / "extra/upper-polygons.json")[k]))
    else:
        cores = [
            v["added"]
            for v in read(D / "extra/fits.json").values()
            if v["status"] != "reuse 49"
        ]
        cores = [Q[51]["lots"][0]] + cores
        polys = shapes("extra")
    links = {}
    ids = set(cores)
    for i in cores:
        if name in ("outer", "original") and i == cores[0]:
            continue
        p = polys[i]
        area = transform(edge.ll, p.buffer(5.01))
        raw = base.meter.fetch(
            "DNRC parcel adjacency",
            c.url,
            dict(
                f="geojson",
                geometry=",".join(map(str, area.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                outFields="PARCELID,PropType",
                outSR=4326,
                geometryPrecision=9,
            ),
        )
        hits = json.loads(raw)
        assert not hits.get("exceededTransferLimit")
        links[i] = {}
        for j, item in enumerate(hits["features"]):
            k = item["properties"]["PARCELID"]
            if k == i or not item["geometry"]:
                continue
            q = c.geometry(item)
            if p.distance(q) > 5:
                continue
            info = c.contact(p, q)
            links[i][k or "unknown-" + str(j)] = dict(
                info, kind=item["properties"]["PropType"]
            )
            if k and item["properties"]["PropType"] in (
                "Vacant Land",
                "Improved Property",
            ):
                ids.add(k)
    records = {k: lookup(k) for k in sorted(ids)}
    ref = records[cores[0]][0]
    assert all(ref) and all(records[i][0] == ref for i in cores)
    flags = read(D / "flags.json")
    block = flags[cores[0]]["block"]
    extra = {}
    for link in links.values():
        for k, row in link.items():
            rec = records.get(k)
            row["status"] = "unknown"
            if rec and all(rec[0]):
                if rec[0] == ref:
                    row.update(status="same_block", block=block)
                    if k not in polys:
                        extra[k] = rec[1]
                else:
                    row["status"] = "other_owner"
            elif k not in records:
                row["status"] = "unverified class"
    save(D / (name + ".json"), links)
    if name == "outer":
        save(
            D / "addition-flags.json",
            {k: dict(records[k][2], block=block) for k in cores},
        )
    print(
        "comparisons",
        sum(map(len, links.values())),
        "additions",
        extra.keys(),
        flush=True,
    )
    clean(name)
    if extra and name == "neighbours":
        (D / "extra").mkdir(exist_ok=True)
        save(D / "extra/upper-polygons.json", extra)
        layers("extra")


def original():
    neighbours("original")


def follow():
    neighbours("outer")
    neighbours("southring")


def extensions():
    from snowrecon_mtnative111 import grids, requests, native, f, Transformer

    folder = stage("extra")
    polys = {**shapes("east"), **shapes("extra")}
    links = read(D / "neighbours.json")
    flags = read(D / "flags.json")
    block = flags[Q[51]["lots"][0]]["block"]
    base_lots = Q[51]["lots"]
    assert len(base_lots) == 4 and all(flags[k]["block"] == block for k in base_lots)
    extras = sorted(
        set(
            i
            for k in base_lots
            for i, v in links[k].items()
            if v.get("block") == block and v["connected"]
        )
        - set(base_lots)
    )
    print(extras, flush=True)
    fits = {}
    for j, i in enumerate(extras):
        lots = sorted(base_lots + [i])
        p = sh.union_all([polys[k] for k in lots])
        fit = b.prev.fit(p)
        status = "eligible" if fit["status"] == "qualified" else fit["status"]
        if p.geom_type != "Polygon":
            status = "disconnected after trimming"
        if lots == Q[49]["lots"]:
            status = "reuse 49"
        elif lots == Q[52]["lots"]:
            status = "reuse 52"
        fits[str(101 + j)] = dict(
            lots=lots, block=block, added=i, fit=fit, status=status
        )
        print(j, i, status, fit["floor_m"], flush=True)
    save(D / "extra/fits.json", fits)
    save(
        D / "extra/retained.json", {k: sh.geometry.mapping(p) for k, p in polys.items()}
    )
    area = transform(
        edge.ll,
        sh.union_all(
            [
                polys[k]
                for v in fits.values()
                if v["status"] == "eligible"
                for k in v["lots"]
            ]
        ),
    )
    products = [v["url"] for v in grids("east")[0]["windows"]]
    # The western additions cross 720 km easting. Verify the neighbouring USGS
    # product with its response, geotransform, source identity and coverage.
    products.append(products[0].replace("x72y511", "x71y511"))
    save(folder / "jobs", dict(grid0=dict(f.n.row("grid0", area), preferred=products)))
    save(folder / "grid0.json", products)
    with patch.object(requests, "head", native.size), patch.object(
        f.n.audit, "fetch_range", native.chunk
    ), patch.object(f.n.audit, "metadata", lambda job: None):
        if not (folder / "grid0.identity").exists():
            b.window("grid0")
    info = read(folder / "grid0.info")
    tests = read(folder / "grid0.identity")
    print(info["bounds"], info["missing"], flush=True)
    assert not info["missing"] and all(
        v["valid"] and v["different"] == 0 and v["resolution_m"] == 1 for v in tests
    )
    save(D / "extra/native.json", [dict(info=info, tests=tests)])


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
