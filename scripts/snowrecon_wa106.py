"""Washington forest-edge windows after the overlap replay."""

import sys
from collections import Counter

import numpy as np
from snowrecon_rescreen106 import D, W, e, k, read, save, scan, sh, transform, u

COUNTIES = ["Pend Oreille", "Stevens", "Ferry", "Columbia", "Garfield", "Asotin"]


def counties():
    u.GROUPS = {"WA Cascades": COUNTIES}
    return u.counties()


def forest():
    meta, _, wk, cols = u.casc.old.ogr(
        f"/vsizip/{u.casc.CACHE}/us/wa-west/WA.zip/PADUS4_0_StateWA.gdb",
        layer="PADUS4_0Fee_State_WA",
        columns=["Unit_Nm", "Mang_Name"],
    )
    col = dict(zip(meta["fields"], cols))
    print(
        sorted(
            {v for v in col["Unit_Nm"] if v and ("Colville" in v or "Umatilla" in v)}
        ),
        flush=True,
    )
    selected = (col["Mang_Name"] == "USFS") & np.isin(
        col["Unit_Nm"], ["Colville National Forest", "Umatilla National Forest"]
    )
    assert selected.any()
    return sh.STRtree([sh.make_valid(p).boundary for p in sh.from_wkb(wk[selected])])


def triage():
    nf = forest()
    windows = {}
    for c, (_, p) in counties().items():
        a, b, x, y = [int(q * 10 // 1) for q in p.bounds]
        windows[c] = {}
        for i in range(a, x + 1):
            for j in range(b, y + 1):
                key = f"{i}_{j}"
                box = k.last.box(key)
                if not p.intersects(box):
                    continue
                q = transform(scan.edge.xy, p.intersection(box))
                if not len(nf.query(q, predicate="dwithin", distance=1000)):
                    continue
                f = k.r.f.fit(box)
                windows[c][key] = {
                    "fit": f,
                    "status": "floor_triage" if f["n"] < 5 else "inventory",
                }
        print(c, Counter(v["status"] for v in windows[c].values()), flush=True)
    save(D / "windows.json", windows)


def acquire():
    for c in ["Columbia", "Garfield"]:
        where = f"COUNTY_NM='{int(counties()[c][0][2:])}'"
        src = u.f.URL + "/query"
        n = e.get(src, where=where, returnCountOnly="true")["count"]
        print(c, n, flush=True)
        for offset in range(0, n, 1000):
            path = W / (c + str(offset) + ".page")
            if path.exists():
                continue
            rows = e.get(
                src,
                where=where,
                outFields="OBJECTID,ORIG_PARCEL_ID,VALUE_LAND,VALUE_BLDG,LANDUSE_CD",
                outSR=5070,
                geometryPrecision=3,
                orderByFields="OBJECTID",
                resultOffset=offset,
                resultRecordCount=1000,
                f="geojson",
            )["features"]
            assert len(rows) == min(1000, n - offset)
            save(path, rows)
    for c, entries in read(D / "windows.json").items():
        if any(v["status"] == "inventory" for v in entries.values()):
            area = sh.union_all(
                [
                    k.last.box(i)
                    for i, v in entries.items()
                    if v["status"] == "inventory"
                ]
            ).envelope.buffer(0.1)
            k.get_shapes(
                "sma-" + c,
                u.c.park.SMA,
                "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')",
                area,
                "OBJECTID",
            )


def strips():
    import hashlib

    from snowrecon_rescreen106 import shared_footprint

    nf = forest()
    result = {}
    candidates = {}
    boxes = []
    for c, entries in read(D / "windows.json").items():
        if not any(v["status"] == "inventory" for v in entries.values()):
            result[c] = {"status": "floor_triage"}
            continue
        area = transform(
            scan.edge.xy,
            sh.union_all(
                [
                    k.last.box(i)
                    for i, v in entries.items()
                    if v["status"] == "inventory"
                ]
            ),
        )
        rows = [x for p in sorted(W.glob(c + "*.page")) for x in read(p)]
        assert (
            len(rows)
            == len({v["id"] for v in rows})
            == {"Columbia": 5477, "Garfield": 4159}[c]
        )
        shapes = [
            e.fs.polygon(sh.geometry.shape(x["geometry"]))
            if x["geometry"]
            else sh.Polygon()
            for x in rows
        ]
        tree = sh.STRtree(shapes)
        masks = dict(
            k.blocks.base(True), sma=sh.STRtree(u.valid(u.source(W / ("sma-" + c))))
        )
        digest = hashlib.sha256()
        counts = Counter()
        for i in sorted(tree.query(area, predicate="intersects")):
            p = shapes[i]
            gap = p.distance(nf.geometries[nf.nearest(p)])
            if gap > 1000:
                continue
            raw = rows[i]
            digest.update(f"{raw['id']}/{scan.private.source_hash(p)}".encode())
            if gap > 5:
                counts["beyond 5 m"] += 1
                continue
            env = transform(scan.edge.ll, p.envelope).buffer(0.001)
            layers = {
                n: transform(scan.edge.xy, u.mask(t, env)) for n, t in masks.items()
            }
            q, metrics = shared_footprint(p, layers)
            if not q.area:
                counts["no private remainder"] += 1
                continue
            gap = q.distance(nf.geometries[nf.nearest(q)])
            if gap > 5:
                counts["over 5 m after survey trim"] += 1
                continue
            counts["edge"] += 1
            attr = raw["properties"]
            lot = attr["ORIG_PARCEL_ID"]
            a = attr["VALUE_LAND"]
            b = attr["VALUE_BLDG"]
            candidates[c + "-" + str(raw["id"])] = {
                "lot": lot,
                "masks": metrics,
                "county": c,
                "shape": q.wkb_hex,
                "gap_m": gap,
                "area_m2": q.area,
                "improved": None if b is None else b > 0,
                "high_value": None if None in (a, b) else a + b >= 1e6,
                "neighbors": [
                    rows[j]["id"]
                    for j in sorted(tree.query(p, predicate="dwithin", distance=5))
                    if j != i
                ],
            }
            boxes.append(transform(scan.edge.ll, q.envelope.buffer(100)).bounds)
        result[c] = {
            "features": len(rows),
            "missing_geometry": sum(not p.area for p in shapes),
            "sha256": digest.hexdigest(),
            "counts": counts,
            "source": u.f.URL,
        }
        print(c, counts, flush=True)
    save(D / "strips.json", result)
    save(W / "candidates", candidates)
    save(W / "boxes", boxes)


def download():
    from unittest.mock import patch

    with patch.object(k, "D", D):
        k.ranges("Blues", read(W / "boxes"))


def corners():
    from unittest.mock import patch

    from snowrecon_rescreen106 import checkmap, se

    tree = forest()
    paths = sorted(W.glob("n4?w1??.tif"))
    bounds = []
    for p in paths:
        with scan.rio.open(p) as src:
            bounds.append(sh.box(*src.bounds))
    candidates = read(W / "candidates")
    blocks = {}
    with (
        patch.object(se, "layers", return_value={"forest": tree}),
        patch.object(e.fs, "mosaics", return_value=(paths, sh.STRtree(bounds))),
    ):
        for i, row in candidates.items():
            p = sh.from_wkb(row.pop("shape"))
            row.update(se.highest(p))
            if row["status"] == "record check":
                row["status"] = "ownership_unverified"
                blocks[i] = {
                    "status": row["status"],
                    "record_field_available": False,
                    "neighbors": len(row["neighbors"]),
                    "fit": k.r.f.fit(transform(scan.edge.ll, p)),
                    **checkmap(transform(scan.edge.ll, p)),
                }
    save(D / "corners.json", candidates)
    save(D / "blocks.json", blocks)
    print(Counter(v["status"] for v in candidates.values()), flush=True)


def garfield():
    from collections import defaultdict

    from snowrecon_rescreen106 import checkmap, se, shared_footprint

    link = "https://services5.arcgis.com/1UmAlNNRc6UDVQ4y/arcgis/rest/services/Garfield_Online_gdb/FeatureServer/14"
    blocks = read(D / "blocks.json")
    rows = read(D / "corners.json")
    features = [x for p in sorted(W.glob("Garfield*.page")) for x in read(p)]
    ids = [x["properties"]["ORIG_PARCEL_ID"] for x in features]
    counts = Counter(ids)
    polys = [e.fs.polygon(sh.geometry.shape(x["geometry"])) for x in features]
    tree = sh.STRtree(polys)
    owner = {}

    def fetch(indices):
        need = sorted(
            {
                ids[i]
                for i in indices
                if ids[i] and counts[ids[i]] == 1 and ids[i] not in owner
            }
        )
        for j in range(0, len(need), 40):
            batch = need[j : j + 40]
            lookup = defaultdict(list)
            x = e.get(
                link + "/query",
                where="PARCEL_ID IN (" + ",".join(map(repr, batch)) + ")",
                outFields="PARCEL_ID,LastName,FirstName",
                returnGeometry="false",
            )
            for f in x["features"]:
                a = f["attributes"]
                token = se.clean_token(
                    " ".join(a[k] or "" for k in ("LastName", "FirstName"))
                )
                lookup[a["PARCEL_ID"]].append(token)
            for i in batch:
                owner[i] = lookup[i][0] if len(lookup[i]) == 1 else None

    roots = {
        i: ids.index(rows[i]["lot"])
        for i in blocks
        if i.startswith("Garfield") and counts[rows[i]["lot"]] == 1
    }
    active = set(roots.values())
    graph = defaultdict(set)
    contacts = {}
    for hop in range(5):
        ring = {
            i: [
                int(j)
                for j in tree.query(polys[i], predicate="dwithin", distance=5)
                if j != i
            ]
            for i in active
            if ids[i] not in contacts
        }
        if not ring:
            break
        fetch(active | {j for vals in ring.values() for j in vals})
        for i, vals in ring.items():
            contact = contacts[ids[i]] = []
            for j in vals:
                length = polys[i].boundary.intersection(polys[j].boundary).length
                same = (
                    se.g.same(owner[ids[i]], owner[ids[j]])
                    if owner.get(ids[i]) and owner.get(ids[j])
                    else None
                )
                contact.append(
                    {
                        "feature": features[j]["id"],
                        "gap_m": polys[i].distance(polys[j]),
                        "shared_m": length,
                        "same_record": same,
                    }
                )
                if same and length > 0 and hop < 4:
                    graph[i].add(j)
                    graph[j].add(i)
                    active.add(j)
    masks = dict(
        k.blocks.base(True), sma=sh.STRtree(u.valid(u.source(W / "sma-Garfield")))
    )
    options = {}
    for key, i in roots.items():
        token = owner.get(ids[i])
        if not token:
            continue
        public = bool(se.m.adapter.PUBLIC.search(token))
        blocks[key].update(
            record_field_available=True,
            status="public record" if public else "record comparison",
            operating_name=token in se.g.operating(),
        )
        if public:
            continue
        for opt in e.options(i, graph):
            if len(opt) > 3:
                break
            label = "+".join(sorted(ids[j] for j in opt))
            if label in options:
                continue
            lots = []
            metrics = {}
            for j in opt:
                p = polys[j]
                env = transform(scan.edge.ll, p.envelope).buffer(0.001)
                layers = {
                    n: transform(scan.edge.xy, u.mask(t, env)) for n, t in masks.items()
                }
                q, metrics[ids[j]] = shared_footprint(p, layers)
                lots.append(q)
            p = sh.union_all(lots)
            if not p.area:
                options[label] = {"status": "no private remainder", "sources": metrics}
                continue
            geo = transform(scan.edge.ll, p)
            f = k.r.f.fit(geo)
            check = checkmap(geo)
            status = (
                se.e.EXCLUDED
                if check["inside_or_5m"] or token in se.g.operating()
                else "boundary review"
                if any(
                    max(v["depth_m"], v["width_m"]) > 5
                    for z in metrics.values()
                    for v in z.values()
                )
                else "fragmented footprint"
                if len(sh.get_parts(p)) != 1
                else f["status"]
            )
            options[label] = {"status": status, "fit": f, "sources": metrics, **check}
    save(D / "blocks.json", blocks)
    save(
        D / "garfield.json", {"source": link, "contacts": contacts, "options": options}
    )
    print(Counter(x["status"] for x in options.values()))


def access():
    from snowrecon_rescreen106 import g

    corners = read(D / "corners.json")
    blocks = read(D / "blocks.json")
    raw = read(W / "candidates")
    travel = g.prev.travel(
        {i: transform(scan.edge.ll, sh.from_wkb(raw[i]["shape"])) for i in blocks}
    )
    for i, row in blocks.items():
        corners[i]["status"] = row["status"]
        row["travel"] = travel[i]
    save(D / "corners.json", corners)
    save(D / "blocks.json", blocks)


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
