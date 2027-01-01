"""Resolve fee versus easement using public geometry. Only export classes and measures."""

import gzip, json, hashlib
from pathlib import Path
from unittest.mock import patch
import snowrecon_interior80 as base
from snowrecon_interior80 import ROOT, sh, edge, transform, read, save, nw, reg, v, c
from snowrecon_easement_wa import NCED
from snowrecon_easement_labels import label
from snowrecon_inholdings70 import m

W = Path("/tmp/sr83a")
OUT = ROOT / "data/snowrecon_us_carbon83"
DOC = ROOT / "docs/snowrecon_us/discretion-wy"
COUNTY = "https://services1.arcgis.com/qEJ3hgR2R81AFChw/arcgis/rest/services/Parcels/FeatureServer/0"
LOTS = ["19820210000500", "19821140000800"]
PAIR = "+".join(LOTS)
DAY = "2027-01-01"
PAD_FIELDS = ["Category", "Mang_Type", "Own_Type", "GAP_Sts", "Des_Tp"]
CLASS = "eholdtype,purpose,pubaccess,year_est,owntype"


def controls():
    with patch.multiple(base, W=W, OUT=OUT, DOC=DOC):
        base.controls()


def projected(g):
    return sh.make_valid(transform(edge.xy, g))


def boundary(lot, layer):
    cut = lot.intersection(layer)
    return dict(**c.depth(lot, layer), width_m=m.width(cut) if cut.area else 0)


def hold(layers):
    return any(max(x["depth_m"], x["width_m"]) > 5 for x in layers.values())


def classification(line, parcel, fee, easement):
    private = parcel.difference(fee)
    if private.covers(line) and easement.covers(line):
        return "easement_on_private"
    if line.intersection(fee).length == line.length:
        return "public_fee_overlap"
    return "mixed"


def lot_only(w, k, parcel, fee, z, t, roads, reference):
    """If the descent leaves the lot, retain the source array and affine exactly."""
    assert list(z.shape) == [
        (reference["bounds"][3] - reference["bounds"][1]),
        (reference["bounds"][2] - reference["bounds"][0]),
    ]
    assert t == base.Affine(1, 0, reference["bounds"][0], 0, -1, reference["bounds"][3])
    land = sh.make_valid(transform(edge.ll, parcel.difference(fee)))
    return nw.measure(w, k, land, z, t, roads)


def resolve_return(line, parcel, fee, original, recompute):
    # Boundaries apply only to fee land. Never cut a private easement from terrain.
    if parcel.difference(fee).covers(line):
        return dict(method="original", return_m=original["return_m"])
    clipped = recompute()
    return dict(method="lot_only", return_m=clipped["return_m"])


def carbon():
    nw.W = W
    source = read(base.OUT / "native.json")
    route = source[LOTS[0]]["measurement"]["routes"]["return"]["line"]["polyline"]
    assert source[PAIR]["measurement"]["routes"]["return"]["line"]["polyline"] == route
    line = projected(sh.LineString(route))
    assert line.length == 513.6852897480994
    segments = [sh.LineString([a, b]) for a, b in zip(line.coords, list(line.coords)[1:])]
    lots = {}
    state = {}
    attrs = {}
    owner = []
    tuples = []
    for k in LOTS:
        ((a, g),) = nw.query(
            W, COUNTY, "pidn,total_imps,total_val,taxyear,name,address,zip", where=f"pidn='{k}'"
        )
        assert a["pidn"] == k
        lots[k] = projected(g)
        owner.append(edge.ob.normalize(a["name"]))
        tuples.append((edge.ob.normalize(a["address"]), a["zip"]))
        attrs[k] = dict(
            tax_year=a["taxyear"],
            positive_improvements=a["total_imps"] > 0,
            high_value=a["total_val"] >= 1000000,
        )
        ((record, h),) = nw.query(W, base.URL, base.FIELDS, where=f"parcelnb='{k}'")
        state[k] = projected(h)
        attrs[k]["state_difference_m2"] = state[k].symmetric_difference(lots[k]).area
    assert owner[0] and owner[0] == owner[1]
    area = sh.union_all(list(lots.values()))
    box = transform(edge.ll, area.envelope.buffer(150)).bounds
    polygons = []
    archive = edge.mt.CACHE / "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    path = f"/vsizip/{archive}/PADUS4_0_StateWY.gdb"
    for name, _ in edge.pyogrio.list_layers(path):
        if not name.startswith("PADUS4_0") or "Comb" in name:
            continue
        fields = PAD_FIELDS + (["EHoldTyp", "d_Pub_Access"] if "Easement" in name else [])
        meta, _, raw, cols = edge.pyogrio.raw.read(path, layer=name, columns=fields, bbox=area.bounds)
        from pyproj import Transformer

        convert = Transformer.from_crs(meta["crs"], 5070, always_xy=True).transform
        for j, g in enumerate(sh.make_valid(sh.from_wkb(raw))):
            g = transform(convert, g)
            if g.intersects(area) or g.intersects(line):
                polygons.append(("PAD-US", dict(zip(meta["fields"], [x[j] for x in cols])), g))
    for a, g in nw.query(W, NCED, CLASS, bounds=box):
        q = projected(g)
        if q.intersects(area) or q.intersects(line):
            polygons.append(("NCED", a, q))

    def union(pred):
        return sh.union_all([g for src, a, g in polygons if pred(src, a)])

    fee = union(lambda src, a: a.get("Category") == "Fee" and a["Own_Type"] != "PVT")
    ease = union(lambda src, a: a.get("Category") == "Easement")
    nced = union(lambda src, a: src == "NCED")
    parts = v.agency(W, box, "carbon")
    sma = projected(sh.union_all([g for _, g in parts]))

    def measure(g):
        return dict(
            area_m2={k: g.intersection(p).area for k, p in lots.items()},
            descent_m=line.intersection(g).length,
            segments_m=[x.intersection(g).length for x in segments],
        )

    table = [dict(layer=src, classes=a, **measure(g)) for src, a, g in polygons]
    print([(x["classes"], x["descent_m"]) for x in table], flush=True)
    checks = {}
    for k, p in lots.items():
        layers = {"PAD-US": boundary(p, fee), "SMA": boundary(p, sma)}
        checks[k] = dict(
            **attrs[k], layers=layers, hold=hold(layers), county=measure(p), state=measure(state[k])
        )

    def coverage(p):
        return label(
            {
                key: dict(
                    pct=100 * p.intersection(g).area / p.area,
                    holder_class=sorted(
                        {
                            (a.get("eholdtype", a.get("EHoldTyp")) or "unknown")
                            for src, a, _ in polygons
                            if src == key and ("eholdtype" in a or "EHoldTyp" in a)
                        }
                    ),
                )
                for key, g in [("PAD-US", ease), ("NCED", nced)]
            },
            True,
        )

    result = classification(line, lots[LOTS[0]], sh.union_all([fee, sma]), ease.intersection(nced))
    out = dict(
        date=DAY,
        geometry_source=COUNTY,
        state=base.URL,
        nced=NCED,
        sma=v.h.SMA,
        classification=result,
        lots=checks,
        same_record=True,
        mail_match=bool(all(tuples[0]) and tuples[0] == tuples[1]),
        shared_edge_m=lots[LOTS[0]].boundary.intersection(lots[LOTS[1]].boundary).length,
        polygons=table,
        SMA=measure(sma),
        public_fee=measure(fee),
        length_m=line.length,
        segments_m=[x.length for x in segments],
        labels={k: coverage(p) for k, p in {**lots, PAIR: area}.items()},
        descent_label=label(
            {
                key: dict(
                    pct=100 * line.intersection(g).length / line.length,
                    holder_class=coverage(area)["checked_layers"][key]["holder_class"],
                )
                for key, g in [("PAD-US", ease), ("NCED", nced)]
            },
            True,
        ),
        easement_terms="unverified",
    )
    out["returns"] = {}
    for k in [LOTS[0], PAIR]:
        site = sh.union_all([lots[j].intersection(state[j]) for j in k.split("+")])
        public = sh.union_all([fee, sma])

        def replay():
            # Use only the original grid, restored from the verified #595 products if needed.
            w = base.W / "native" / k
            ref = source[k]["grid"]
            assert read(w / "block.info") == ref
            z = base.np.load(w / "block.npy", mmap_mode="r")
            t = base.Affine(1, 0, ref["bounds"][0], 0, -1, ref["bounds"][3])
            g = transform(edge.ll, site)
            return lot_only(w, k, site, public, z, t, nw.n.roads(g, g.centroid.x), ref)

        out["returns"][k] = resolve_return(line, site, public, source[k]["measurement"], replay)
    save(OUT / "carbon.json", out)
    print(result, out["labels"], out["shared_edge_m"], out["mail_match"], flush=True)
    assert (
        result == "easement_on_private"
        and state[LOTS[0]].covers(line)
        and not any(x["hold"] for x in checks.values())
    )


def diligence():
    import csv, io, requests
    import snowrecon_us72 as cats

    nw.W = W
    names = cats.operating()
    url = cats.ut.IRS.replace("_ut.", "_wy.")
    before = nw.guard()
    response = requests.get(url, timeout=60)
    with (W / "log").open("a") as log:
        print(
            json.dumps(
                dict(
                    url=url,
                    bytes=len(response.content),
                    http=response.status_code,
                    before=before,
                    after=nw.guard(),
                )
            ),
            file=log,
        )
    response.raise_for_status()
    irs = cats.exempt_index(csv.DictReader(io.StringIO(response.content.decode("latin1"))), names)
    doc = dict(
        irs_sha256=hashlib.sha256(response.content).hexdigest(),
        categories={k: len(v[0]) for k, v in irs.items()},
        facilities={},
        lots={},
        date=DAY,
    )
    identities = []
    geo = []
    for k in LOTS:
        ((a, h),) = nw.query(W, base.URL, base.FIELDS, where=f"parcelnb='{k}'")
        people, unit = base.identity(a)
        identities.append((people, unit))
        doc["lots"][k] = dict(
            irs=[kind for kind, index in irs.items() if cats.matches(index, people, unit)],
            operating_name=bool(names.intersection(people)),
        )
        geo.append(h)
    assert identities[0][0] == identities[1][0]
    doc["same_tuple"] = bool(identities[0][1] and identities[0][1] == identities[1][1])
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    features = [
        f for f in read(path)["features"] if f["geometry"] and f["properties"]["status"] == "operating"
    ]
    for name in ["Snowy Range", "Medicine Bow", "Red Lodge Mountain"]:
        hits = [
            sh.geometry.shape(f["geometry"])
            for f in features
            if name.lower() in (f["properties"].get("name") or "").lower()
        ]
        if not hits:
            doc["facilities"][name] = dict(status="no separate operating feature by this name")
            continue
        (shape,) = hits
        mt = name == "Red Lodge Mountain"
        fields = "OwnerName,OwnerAddress1,OwnerCity,OwnerState,OwnerZipCode" if mt else base.FIELDS
        site = dict(
            shape=shape.geom_type,
            distance_m=projected(shape).distance(projected(sh.union_all(geo))),
            sampled=0,
            record_matches=0,
            tuple_matches=0,
        )
        for a, g in nw.query(W, nw.MT if mt else base.URL, fields, bounds=shape.buffer(0.0001).bounds):
            if not shape.intersects(g):
                continue
            site["sampled"] += 1
            if mt:
                people = [edge.ob.normalize(a["OwnerName"])]
                unit = cats.ut.tuple_key(
                    a["OwnerAddress1"],
                    " ".join(filter(None, [a["OwnerCity"], a["OwnerState"]])),
                    a["OwnerZipCode"],
                )
            else:
                people, unit = base.identity(a)
            site["record_matches"] += int(any(set(people).intersection(n) for n, _ in identities))
            site["tuple_matches"] += int(bool(unit and any(unit == u for _, u in identities)))
        doc["facilities"][name] = site
    zone = read(base.OUT / "land.json")["zoning"]["source"]
    rows = list(nw.query(W, zone, "ZONE,CATEGORY", bounds=sh.union_all(geo).bounds))
    doc["category_codes"] = sorted(
        {a["CATEGORY"] for a, g in rows if a["CATEGORY"] and g.intersects(sh.union_all(geo))}
    )
    doc.update(
        zoning_source=zone,
        zoning_hits=sum(g.intersects(sh.union_all(geo)) for _, g in rows),
        zoning="unknown",
        rule10="unresolved",
    )
    print(doc, flush=True)
    save(OUT / "checks.json", doc)


def retry():
    nw.W = W
    assert read(OUT / "carbon.json")["classification"] == "easement_on_private"
    w = nw.folder("retry")
    with gzip.open(base.OUT / "paths.jsonl.gz") as f:
        todo = [r for r in map(json.loads, f) if r["land"] == "no parcel geometry"]
    assert len(todo) == 30
    for r in todo:
        path = w / r["id"]
        if path.exists():
            continue
        line = base.route(r["id"].split(".")[0], r["line"])
        box = transform(edge.ll, line.buffer(10)).bounds
        path.touch(exist_ok=False)
        try:
            rows = list(nw.query(w, base.URL, "FID,parcelnb,jurisdicti", bounds=box))
            hits = [p for a, h in rows if (p := projected(h)).intersects(line)]
            save(
                path,
                dict(
                    bounds=box,
                    returned=len(rows),
                    intersecting=len(hits),
                    land="intersection" if hits else "no_geometry (services3.arcgis.com)",
                ),
            )
        except Exception as exc:
            save(
                path,
                dict(bounds=box, land="pending_retry (services3.arcgis.com)", error=type(exc).__name__),
            )
        print(path.name, read(path)["land"], flush=True)
    save(OUT / "retry.json", {r["id"]: read(w / r["id"]) for r in todo})


def closure():
    import requests
    from email.utils import parsedate_to_datetime

    nw.W = W
    if not (W / "current").exists():
        save(
            W / "current",
            nw.fetch(
                W,
                nw.TNM,
                dict(
                    bbox="-124,48,-118,50",
                    datasets="National Elevation Dataset (NED) 1/3 arc-second Current",
                    max=500,
                ),
            ),
        )
    catalog = read(W / "current")
    old = read(base.OUT / "meter.json")["runs"]["outer-halo0"]["requests"]
    tiles = read(W / "tiles") if (W / "tiles").exists() else {}
    sizes = {x["tile"]: x["size"] for x in old}
    sizes["n49w121"] = (c.DEM / "USGS_13_n49w121.tif").stat().st_size
    for tile, size in sorted(sizes.items()):
        if tile in tiles:
            continue
        (item,) = [x for x in catalog["items"] if tile in x["title"].lower()]
        url = edge.mt.AWS + tile + "/USGS_13_" + tile + ".tif"
        before = nw.guard()
        resp = requests.head(url, timeout=30)
        with (W / "log").open("a") as log:
            print(
                json.dumps(
                    dict(
                        url=url,
                        method="HEAD",
                        bytes=0,
                        http=resp.status_code,
                        before=before,
                        after=nw.guard(),
                    )
                ),
                file=log,
            )
        resp.raise_for_status()
        current = int(resp.headers["Content-Length"])
        date = parsedate_to_datetime(resp.headers["Last-Modified"]).date().isoformat()
        print(tile, size, current, date, item["publicationDate"], flush=True)
        assert current == size and date <= "2026-12-31" and item["publicationDate"] <= "2026-12-31"
        tiles[tile] = dict(
            source=url,
            publication=item["publicationDate"],
            catalog_bytes=item["sizeInBytes"],
            bounds=item["boundingBox"],
            bytes=current,
            previous_bytes=size,
            modified=date,
        )
    save(W / "tiles", tiles)
    close_table(tiles)


def close_table(tiles):
    rows = {}
    for key, r in read(base.OUT / "seams.json").items():
        x, y = map(int, key.split("_"))
        footprint = transform(
            edge.ll, sh.box(12000 * x, 12000 * y, 12000 * (x + 1), 12000 * (y + 1)).segmentize(100)
        )
        boxes = [tiles[t]["bounds"] for t in r["tiles"]]
        covered = sh.union_all([sh.box(b["minX"], b["minY"], b["maxX"], b["maxY"]) for b in boxes])
        assert covered.covers(footprint)
        rows[key] = dict(
            status="partial_final (nodata)",
            reason="Within indexed tile extents. No finite elevation in the #595 5 km apron mosaic. No newer product.",
            tiles=r["tiles"],
            missing=r["missing"],
            finite=r["cells"],
            terminals=r["terminals"],
        )
    save(OUT / "closure.json", dict(checked=DAY, source=nw.TNM, tiles=tiles, cores=rows))


def publish():
    nw.W = W
    d = read(OUT / "carbon.json")
    checks = read(OUT / "checks.json")
    prior = read(base.OUT / "land.json")
    cards = {}
    assert d["classification"] == "easement_on_private"
    for k in [LOTS[0], PAIR]:
        r = prior["layouts"][k]
        x = r["lidar"]
        assert r["status"] == "review" and x["missing"] == 0 and x["return_m"] == 172.336669921875
        cards[k] = dict(
            lots=k.split("+"),
            classification=r["classification"],
            rule10=checks["rule10"],
            status="review",
            label=d["labels"][k],
            descent=d["descent_label"],
            getting_there_km=r["getting_there_km"],
            fit=r["fit"],
            survey_lines=r["survey_lines"],
            map=r["public_checks"]["map"],
            cat_coverage=r["public_checks"]["route_easement_m"]["cat"],
            terrain={
                name: x[name]
                for name in [
                    "return_m",
                    "vertical_m",
                    "road_m",
                    "steep_pct",
                    "steep_max_run_m",
                    "days",
                    "required",
                ]
            },
            exposure_m2=x["exposure"]["avalanche_exposure"]["area_m2"],
            clear={name: r["clear"] for name, r in x["routes"].items()},
            handoff=dict(
                easement_terms="unverified",
                deed_limits="unknown",
                exchange="unknown",
                winter_access="unknown",
                legal_access="unknown",
                sale="unknown",
                positive_improvements=any(d["lots"][j]["positive_improvements"] for j in k.split("+")),
                high_value=any(d["lots"][j]["high_value"] for j in k.split("+")),
            ),
        )
    save(DOC / "cards.json", cards)
    save(
        OUT / "meter.json", dict(research=nw.logs(W), retry=nw.logs(W / "retry"), final_free=nw.guard())
    )


if __name__ == "__main__":
    import argparse

    W.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    actions = {f.__name__: f for f in [controls, carbon, diligence, retry, closure, publish]}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", choices=actions, nargs="+")
    for step in parser.parse_args().steps:
        actions[step]()
