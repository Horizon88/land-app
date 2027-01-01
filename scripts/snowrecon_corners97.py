"""Fallback on the published private Montana return endpoints. No raw parcel attributes on disk."""

import gzip, hashlib, json, sys
from collections import defaultdict
import snowrecon_field91 as f
from snowrecon_field91 import edge, sh, transform, read, save, US, b
import snowrecon_result95 as r
from snowrecon_gate2_private import feature

D = US / "corners97"
W = r.ROOT / ".west/corners97"
for folder in [D, W]:
    folder.mkdir(exist_ok=True, parents=True)
r.LOG = D / "requests.json"
r.log = (
    read(r.LOG)
    if r.LOG.exists()
    else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
)
u = read(f.OUT / "union.json")
assert u["sha256"] == "c9199bfc991badde09505b55e708d2fc2e51b4f35f363d64d5aadea97d45f39d"
assert (
    hashlib.sha256(
        "".join(
            k + " " + v["sha256"] + "\n" for k, v in sorted(u["windows"].items())
        ).encode()
    ).hexdigest()
    == u["sha256"]
)
url = f.a.URL["MT"] + "/query"


def paths():
    with gzip.open(f.OUT / "paths.jsonl.gz") as fp:
        for line in fp:
            x = json.loads(line)
            yield x, sh.geometry.shape(feature(x)["geometry"])


def forest():
    _, _, g, c = edge.pyogrio.raw.read(
        f"/vsizip/{edge.mt.CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Mang_Name"],
    )
    return sh.STRtree(sh.get_parts(sh.from_wkb(g[c[0] == "USFS"])))


def query(key, **params):
    return r.data(
        key,
        url,
        dict(
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
            returnGeometry="true",
            **params,
        ),
    )


def endpoints():
    pts = sorted(
        set(
            tuple(round(a, 8) for a in line.coords[i])
            for x, line in paths()
            for i in (0, -1)
        )
    )
    print(len(pts), flush=True)
    oids = set()
    for j in range(0, len(pts), 65):
        dest = W / ("pts" + str(j))
        if not dest.exists():
            args = dict(
                spatialRel="esriSpatialRelIntersects",
                geometryType="esriGeometryMultipoint",
                geometry=json.dumps({"points": pts[j : j + 65]}, separators=(",", ":")),
                inSR=4326,
                where="PropType IN ('Improved Property','Vacant Land')",
                returnIdsOnly="true",
                f="json",
            )
            d = r.data("Endpoint IDs", url, args)
            assert d and "objectIds" in d
            save(dest, d["objectIds"] or [])
        oids.update(read(dest))
        print(j, len(oids), flush=True)
    for j in range(0, len(oids), 55):
        dest = W / ("polys" + str(j))
        if dest.exists():
            continue
        ids = sorted(oids)[j : j + 55]
        d = query(
            "Endpoint lots",
            where="OBJECTID IN (" + ",".join(map(str, ids)) + ")",
            outFields="PARCELID,OBJECTID",
        )
        assert d and len(d["features"]) == len(ids), len(d["features"])
        save(dest, d["features"])
    tree = forest()
    lots = {}
    for dest in W.glob("polys*"):
        for item in read(dest):
            i = item["properties"]["PARCELID"]
            if not i or i in lots:
                continue
            p = transform(edge.xy, sh.make_valid(sh.geometry.shape(item["geometry"])))
            distance = p.distance(tree.geometries[tree.nearest(p)])
            lots[i] = dict(nf_m=distance, geometry=item["geometry"])
    save(W / "lots", lots)
    print(
        "lots",
        len(lots),
        "eligible",
        sum(v["nf_m"] <= 5 for v in lots.values()),
        flush=True,
    )


from snowrecon_dd_mt import classify
from snowrecon_ut_blocks_finish import contact
import numpy as np
from functools import lru_cache


@lru_cache(None)
def prior():
    refs = defaultdict(set)
    for k, v in f.previous().items():
        for i in k.split("+"):
            refs[i].update(v)
    for x in read(f.OUT / "field.json")["layouts"].values():
        for i in x["lots"]:
            refs[i].add("site91/field.json")
    for i in read(US / "site93/park-land.json")["ledger"]:
        refs[i].add("site93/park-land.json")
    for i in read(US / "sweetgrass-result/easements.json"):
        refs[i].add("sweetgrass-result/index.md")
    return refs


def comparable(x):
    return edge.ob.normalize(x)


def groups():
    lots = read(W / "lots")
    own = {}
    for j in range(0, len(lots), 50):
        ids = sorted(lots)[j : j + 50]
        d = r.data(
            "Recorded group",
            url,
            dict(
                f="json",
                returnGeometry="false",
                where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
                outFields="PARCELID,OwnerName",
            ),
        )
        for z in d["features"]:
            a = z["attributes"]
            own[a["PARCELID"]] = a["OwnerName"] or ""
    assert set(own) == set(lots)
    tokens = {}
    for i in sorted(lots):
        value = comparable(own[i])
        lots[i].update(
            recorded_class=classify(own[i]),
            group=tokens.setdefault(value, len(tokens) + 1) if value else None,
        )
    save(W / "classified", lots)


def geometry(x):
    return edge.polygon(transform(edge.xy, sh.geometry.shape(x["geometry"])))


def components(lots, polys):
    keys = sorted(lots)
    tree = sh.STRtree([polys[i] for i in keys])
    remaining = set(keys)
    for i in keys:
        if i not in remaining:
            continue
        remaining.remove(i)
        group = [i]
        for k in group:
            for index in tree.query(polys[k], predicate="intersects"):
                j = keys[index]
                if (
                    j in remaining
                    and lots[i]["group"]
                    and lots[j]["group"] == lots[i]["group"]
                    and contact(polys[k], polys[j])["connected"]
                ):
                    remaining.remove(j)
                    group.append(j)
        yield sorted(group)


def rank():
    lots = read(W / "classified")
    polys = {i: geometry(v) for i, v in lots.items()}
    keys = sorted(lots)
    tree = sh.STRtree([polys[i] for i in keys])
    ends = defaultdict(list)
    for x, line in paths():
        for j, key in [(0, "top_m"), (-1, "bottom_m")]:
            pt = sh.Point(edge.xy(*line.coords[j]))
            for ix in tree.query(pt, predicate="intersects"):
                ends[keys[ix]].append((x[key], x["id"], x["selection"]))
    ledger = {}
    for i, v in lots.items():
        e = sorted(ends[i], reverse=True)
        ledger[i] = dict(
            nf_m=v["nf_m"],
            area_m2=polys[i].area,
            endpoint=e[0] if e else None,
            paths=sorted(set(x[1] for x in e)),
            previous=sorted(prior()[i]),
            recorded_class=v["recorded_class"],
        )
    save(D / "lots.json", ledger)
    peaks = read(D / "peaks.json")
    rows = []
    for ids in components(lots, polys):
        corners = [i for i in ids if lots[i]["nf_m"] <= 5 and ends[i]]
        if not corners:
            continue
        verified = [i for i in corners if peaks[i].get("within_5m")]
        high = (
            max(verified, key=lambda i: peaks[i]["high_m"])
            if verified
            else max(corners, key=lambda i: max(ends[i]))
        )
        z, path, selection = max(ends[high])
        if verified:
            z = peaks[high]["high_m"]
        poly = sh.union_all([polys[i] for i in ids])
        fit = b.prev.fit(poly)
        height = z - fit["floor_m"] if fit["floor_m"] is not None else None
        row = dict(
            cell_verified=bool(verified),
            id=edge.bid("MT", ids),
            lots=ids,
            recorded_class=lots[high]["recorded_class"],
            group_known=bool(lots[high]["group"]),
            corner=high,
            nf_m=lots[high]["nf_m"],
            elevation_m=z,
            path=path,
            area_m2=poly.area,
            fit=fit,
            above_m=height,
            product=height * poly.area if height is not None else None,
            new_paths=sorted(
                {x[1] for i in corners for x in ends[i] if x[2] != "top 40"}
            ),
        )
        rows.append(row)
    rows.sort(key=lambda x: -(x["product"] if x["product"] is not None else -1e30))
    save(D / "blocks.json", rows)
    save(
        W / "top",
        [
            x
            for x in rows
            if x["cell_verified"]
            and x["new_paths"]
            and x["group_known"]
            and x["fit"]["status"] == "qualified"
        ][:20],
    )
    print(
        "blocks",
        len(rows),
        "qualified",
        sum(x["fit"]["status"] == "qualified" for x in rows),
        "new",
        sum(bool(x["new_paths"]) for x in rows),
        flush=True,
    )


def peaks():
    import math
    from rasterio.mask import mask
    from contextlib import ExitStack

    tree = forest()
    result = {}
    with ExitStack() as stack:
        rasters = {}
        for i, x in read(W / "lots").items():
            if x["nf_m"] > 5:
                continue
            g = sh.geometry.shape(x["geometry"])
            a, c, d, e = g.bounds
            tiles = [
                f"n{y+1}w{-z}"
                for y in range(math.floor(c), math.ceil(e))
                for z in range(math.floor(a), math.ceil(d))
            ]
            missing = []
            peaks = []
            for k in tiles:
                file = edge.mt.CACHE / "dem" / ("USGS_13_" + k + ".tif")
                if not file.exists():
                    missing.append(k)
                    continue
                if k not in rasters:
                    rasters[k] = stack.enter_context(edge.rio.open(file))
                ds = rasters[k]
                z, t = mask(ds, [g], crop=True, filled=False, indexes=1)
                if not z.count():
                    continue
                y, j = np.unravel_index(z.argmax(), z.shape)
                point = sh.Point(edge.xy(*(t * (j + 0.5, y + 0.5))))
                cell = transform(edge.xy, sh.box(*(t * (j, y + 1)), *(t * (j + 1, y))))
                peaks.append(
                    (
                        float(z.max()),
                        point.distance(tree.geometries[tree.nearest(point)]),
                        cell.distance(tree.geometries[tree.nearest(cell)]),
                    )
                )
            if missing or not peaks:
                result[i] = dict(missing=missing)
                continue
            high, gap, foot = min(peaks, key=lambda a: (-a[0], a[2]))
            result[i] = dict(
                high_m=high, center_gap_m=gap, cell_gap_m=foot, within_5m=foot <= 5
            )
    save(D / "peaks.json", result)
    print(
        len(result),
        sum("high_m" in x for x in result.values()),
        sum(x.get("within_5m", False) for x in result.values()),
    )


def rings():
    lots = read(W / "classified")
    for x in read(W / "top"):
        root = x["corner"]
        dest = W / ("ring" + root)
        if dest.exists():
            continue
        records = {root: lots[root]}
        links = {}
        for depth in range(3):
            todo = sorted(set(records) - set(links))
            if not todo:
                break
            bounds = (
                sh.union_all([sh.geometry.shape(records[i]["geometry"]) for i in todo])
                .buffer(0.00002)
                .bounds
            )
            d = r.data(
                "Neighbour inventory",
                url,
                dict(
                    f="json",
                    geometry=",".join(map(str, bounds)),
                    geometryType="esriGeometryEnvelope",
                    spatialRel="esriSpatialRelIntersects",
                    inSR=4326,
                    returnIdsOnly="true",
                    where="1=1",
                ),
            )
            assert d
            rows = {}
            for batch in f.a.chunks(d["objectIds"], 60):
                q = query(
                    "Adjoining lots",
                    where="OBJECTID IN (" + ",".join(map(str, batch)) + ")",
                    outFields="OBJECTID,PARCELID,PropType,OwnerName",
                )
                assert q and len(q["features"]) == len(batch)
                for v in q["features"]:
                    if not v["geometry"]:
                        continue
                    a = v["properties"]
                    i = a["PARCELID"] or "object-" + str(a["OBJECTID"])
                    rows[i] = (
                        comparable(a["OwnerName"]),
                        a["PropType"],
                        v["geometry"],
                        geometry(v),
                    )
            for i in todo:
                links[i] = {}
                own, _, _, p = rows[i]
                assert own
                for j, (other, kind, g, poly) in rows.items():
                    if i == j or p.distance(poly) > 5:
                        continue
                    c = contact(p, poly)
                    reason = (
                        "other or unknown group"
                        if own != other
                        else (
                            "public or nonprivate class"
                            if kind not in ("Improved Property", "Vacant Land")
                            else (
                                "no shared edge or permissible overlap"
                                if not c["connected"]
                                else "same group"
                            )
                        )
                    )
                    links[i][j] = dict(reason=reason, **c)
                    if reason == "same group" and j not in records:
                        if depth == 2:
                            links[i][j]["reason"] = "outside three-lot reach"
                        else:
                            records[j] = dict(geometry=g)
        save(dest, dict(links=links, records=records))
        print(root, len(records), flush=True)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
