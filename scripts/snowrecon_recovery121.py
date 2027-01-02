"""Audit eastern Oregon first, then reconcile the #759 evidence gaps."""

from snowrecon_eor120 import US, read, save, df

D = US / "recovery121"
E = US / "extension119"


def prior():
    p = US / "eor120"
    rows = read(p / "native.json")
    cap = read(p / "capacity.json")
    assert len(rows) == 15 and all(r["cells"] == r["valid"] > 0 for r in rows)
    assert all(
        r["stops"]["longest"]["drop_m"] < 145 for r in rows if r["id"] not in cap
    )
    assert len(cap) == 2 and all(x["days"] < 3 for a in cap.values() for x in a)
    assert (
        sum(r["stops"]["above_within"] for r in rows)
        == sum(x["endpoints"] for a in cap.values() for x in a)
        == 1004
    )
    save(
        D / "prior.json",
        dict(
            source="eor120",
            counts=read(p / "summary.json"),
            measured=len(rows),
            short=len(rows) - len(cap),
            capacity_short=cap,
            terrain_clear=0,
        ),
    )


from snowrecon_extension119 import (
    doc,
    alias,
    replay,
    station_ids,
    signature,
    fs,
    permitted_footprint,
    masks,
    transform,
    sh,
    Counter,
    defaultdict,
    ROOT,
)
import snowrecon_se103 as se
import snowrecon_eor120 as meter
from unittest.mock import patch

W = ROOT / ".west/rec121"


def get(url, kind, params):
    with patch.object(meter, "D", D):
        return meter.get(url, kind, params)


def inputs():
    pos = [r for r in doc("extension119/population") if r["reason"] == "missing_cache"]
    mis = doc("extension119/missing")
    assert len(pos) == 33 and len(mis) == 275
    return pos, mis


def keys():
    pos, mis = inputs()
    need = {r["id"] for r in pos + mis}
    by = {}
    for v in doc("id74/sites")["sites"].values():
        by[alias("ID", v["lots"])] = (v["county"], v["lots"])
    for v in doc("east-or/index")["rows"]:
        c = v["snowrecon_id"].split("-")[1]
        lots = v["parcel"].split(" + ")
        by[alias("OR", [c + "|" + j for j in lots])] = (c, lots)
    for v in doc("king101/fill"):
        by[alias("OR", [v["code"] + "|" + v["lot"]])] = (v["code"], [v["lot"]])
    for k in list(doc("se103/peaks")) + list(doc("se103/layouts")):
        by[alias("ID", k.split("+"))] = (k.split("-")[0], k.split("+"))
    return {k: v for k, v in by.items() if k in need}


def targets():
    out = defaultdict(set)
    ns = doc("se103/neighbors")
    for c, ks in keys().values():
        if c in ["41001", "41061", "41063"]:
            continue
        out[c].update(ks)
        for k in ks:
            out[c].update(
                v["feature"]
                for v in ns.get(k, {}).get("contacts", [])
                if v["same_record"] and v["shared_m"] > 0
            )
    for v in doc("id74/sites")["sites"].values():
        if alias("ID", v["lots"]) in keys_cached:
            out[v["county"]].update(v["ledger"])
    return out


def acquire():
    prior()
    W.mkdir()
    (W / "marker").touch()
    save(D / "disk.json", dict(start=df(), requests=[]))
    jobs = targets()
    for c, ks in jobs.items():
        url, field = source(c)
        print(c, len(ks), field, flush=True)
        try:
            schema = get(url, "schema " + c, dict(f="json"))
            print([v["name"] for v in schema["fields"]][:28], flush=True)
            if c == "41059":
                continue
            for i in range(0, len(ks), 65):
                batch = sorted(ks)[i : i + 65]
                ids = (
                    ",".join(j.split("-")[-1] for j in batch)
                    if field == "OBJECTID"
                    else ",".join("'" + j.replace("'", "''") + "'" for j in batch)
                )
                q = dict(
                    f="geojson",
                    where=field + " IN (" + ids + ")",
                    outFields=field + (",Parcel_ID" if field == "OBJECTID" else ""),
                    outSR=5070,
                    geometryPrecision=2,
                    returnGeometry="true",
                    returnZ="false",
                    returnM="false",
                )
                d = get(url + "/query", "parcel " + c + " " + str(i), q)
                assert not d.get("exceededTransferLimit")
                print(i, len(d["features"]), flush=True)
                save(W / (c + str(i)), d["features"])
        except Exception as ex:
            print(c, type(ex).__name__, flush=True)


def source(c):
    if c.isdigit():
        return doc("eor100/summary")["counties"][c]["source"], (
            "map_tax" if c == "41059" else "MapTaxlot"
        )
    if c in ["Boundary", "Shoshone"]:
        return se.m.source(c)[:2]
    return doc("se103/sources")[c]["url"], "OBJECTID"


keys_cached = keys()


def geometries(c):
    field = source(c)[1]
    out = defaultdict(list)
    for path in W.glob(c + "[0-9]*"):
        for f in read(path):
            v = f["properties"]
            key = (
                c + "-" + str(v[field])
                if field == "OBJECTID"
                else str(v[field]).strip()
            )
            if f["geometry"]:
                out[key].append(
                    (
                        f.get("id", v.get("FID")),
                        fs.polygon(sh.make_valid(sh.geometry.shape(f["geometry"]))),
                    )
                )
    return out


def layers():
    import numpy as np

    for c in ("41059", "41023"):
        ks = targets()[c]
        field = "map_tax" if c == "41059" else "MapTaxlot"
        if (W / (c + "0")).exists() and c == "41059":
            continue
        ids = ",".join("'" + j + "'" for j in sorted(ks))
        q = dict(
            f="geojson",
            where=field + " IN (" + ids + ")",
            outFields="FID," + field + (",MNAM" if c == "41023" else ""),
            outSR=5070,
            geometryPrecision=2,
            returnGeometry="true",
        )
        d = get(source(c)[0] + "/query", "check " + c, q)
        assert not d.get("exceededTransferLimit")
        blocks = {}
        for v in d["features"]:
            p = v["properties"]
            raw = p.pop("MNAM", None)
            token, flags = meter.identity(raw, None, None) if raw else (None, {})
            p.update(
                block=blocks.setdefault(token, len(blocks) + 1) if token else None,
                flags=flags,
            )
        save(W / (c + "0"), d["features"])
    for name, url, where in [
        ("idl", se.m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
        ("sma", se.u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
    ]:
        folder = W / name
        folder.mkdir(exist_ok=True)
        ids = set()
        for c in targets():
            if c.isdigit():
                continue
            area = transform(
                fs.ll,
                sh.union_all(
                    [p.envelope for a in geometries(c).values() for _, p in a]
                ),
            ).envelope.buffer(0.001)
            a = get(
                url + "/query",
                name + " " + c,
                dict(
                    f="json",
                    where=where,
                    geometry=",".join(map(str, area.bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    returnIdsOnly="true",
                ),
            )
            ids.update(a["objectIds"] or [])
        print(name, len(ids), flush=True)
        for i in range(0, len(ids), 150):
            dest = folder / str(i)
            if dest.exists():
                continue
            batch = sorted(ids)[i : i + 150]
            a = get(
                url + "/query",
                name + " batch " + str(i),
                dict(
                    f="geojson",
                    objectIds=",".join(map(str, batch)),
                    outFields="OBJECTID",
                    outSR=4326,
                    geometryPrecision=8,
                ),
            )
            assert len(a["features"]) == len(batch)
            dest.write_bytes(
                sh.GeometryCollection(
                    [
                        sh.geometry.shape(x["geometry"])
                        for x in a["features"]
                        if x["geometry"]
                    ]
                ).wkb
            )
        (folder / "done").touch()


def retain():
    se.W = W
    trees = se.layers()
    peaks = doc("se103/peaks")
    for c in targets():
        if c.isdigit():
            continue
        out = {}
        deltas = []
        for j, a in geometries(c).items():
            if len(a) != 1:
                continue
            g = a[0][1]
            p, cuts = permitted_footprint(
                g, se.public_layers(g, g.envelope.buffer(0.1).envelope)
            )
            v = peaks.get(j)
            delta = p.area - v["area_m2"] if v else None
            if v:
                deltas.append(round(delta, 2))
            out[j] = dict(shape=p.wkb_hex, area_m2=p.area, delta_m2=delta, layers=cuts)
        save(W / ("cut" + c), out)
        print(
            c,
            len(out),
            sum(x["area_m2"] > 0 for x in out.values()),
            Counter(deltas).most_common(3),
            flush=True,
        )
    trees = masks()
    for c in ("41023", "41059"):
        out = {}
        for k, items in geometries(c).items():
            for oid, g in items:
                p, cuts = permitted_footprint(
                    g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
                )
                out[str(oid)] = dict(shape=p.wkb_hex, area_m2=p.area, layers=cuts)
        save(W / ("cut" + c), out)


def grant():
    c = "41023"
    records = read(W / (c + "0"))
    found = {v["properties"]["MapTaxlot"]: v["properties"] for v in records}
    shapes = geometries(c)
    supp = {}
    for r in inputs()[0]:
        county, ks = keys_cached[r["id"]]
        if county != c:
            continue
        b = [found[k]["block"] for k in ks]
        if not b[0] or b[0] != b[1]:
            continue
        area = sh.union_all([shapes[k][0][1] for k in ks]).envelope.buffer(6)
        d = get(
            source(c)[0] + "/query",
            "Grant neighbors " + r["id"],
            dict(
                f="geojson",
                where="1=1",
                geometry=",".join(map(str, area.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=5070,
                outFields="FID,MNAM,AIMP,ALND",
                outSR=5070,
                geometryPrecision=2,
                returnGeometry="true",
            ),
        )
        assert not d.get("exceededTransferLimit")
        seeds = {found[k]["FID"] for k in ks}
        rows = {}
        for v in d["features"]:
            a = v["properties"]
            if v["geometry"]:
                token, flags = (
                    meter.identity(a["MNAM"], a["AIMP"], a["ALND"])
                    if a["MNAM"]
                    else (None, {})
                )
                rows[a["FID"]] = (
                    token,
                    flags,
                    fs.polygon(sh.make_valid(sh.geometry.shape(v["geometry"]))),
                )
        t = {rows[k][0] for k in seeds}
        assert len(t) == 1 and None not in t
        supp[r["id"]] = {
            str(i): dict(same=token in t, flags=flags, shape=g.wkb_hex)
            for i, (token, flags, g) in rows.items()
            if i in seeds or area.intersects(g)
        }
    save(W / "grant-extra", supp)
    trees = masks()
    cuts = read(W / "cut41023")
    for items in supp.values():
        for k, v in items.items():
            if k in cuts or not v["same"]:
                continue
            g = sh.from_wkb(v["shape"])
            p, details = permitted_footprint(
                g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
            )
            cuts[k] = dict(shape=p.wkb_hex, area_m2=p.area, layers=details)
    save(W / "cut41023", cuts)


def unverified():
    """Recover geometry only. The six #675 holds remain in force."""
    from snowrecon_extension119 import data

    sources = {
        c: v["source"]
        for g in doc("retry90/unions")["groups"].values()
        for c, v in g["counties"].items()
        if c in ["Idaho", "Elmore"]
    }
    out = {}
    for c, url in sources.items():
        g = data("id105/blocks")[c]
        groups = [
            v["parts"]
            for v in g["layouts"]
            if ((v.get("terrain") or {}).get("fit") or {}).get("n") == 5
        ]
        ids = sorted(set(i for a in groups for i in a))
        meta = get(url, "schema " + c, dict(f="json"))
        field = next(
            v["name"] for v in meta["fields"] if v["type"] == "esriFieldTypeOID"
        )
        d = get(
            url + "/query",
            "archive " + c,
            dict(
                f="geojson",
                objectIds=",".join(map(str, ids)),
                outFields=field,
                outSR=4326,
                geometryPrecision=7,
                returnGeometry="true",
            ),
        )
        polygons = {
            int(v["properties"][field]): fs.polygon(
                transform(fs.xy, sh.geometry.shape(v["geometry"]))
            )
            for v in d["features"]
        }
        assert set(ids) == set(polygons)
        for a in groups:
            k = alias("ID", [c + "-" + str(i) for i in a])
            layers = [g["lots"][str(i)]["sources"] for i in a]
            assert all(
                max(v["width_m"], v["depth_m"]) <= 5
                for group in layers
                for v in group.values()
            )
            p = sh.union_all([polygons[i] for i in a])
            xy = transform(fs.ll, p).centroid
            f = replay(xy.y, xy.x)
            r = next(x for x in inputs()[1] if x["id"] == k)
            print(c, k, signature(f), r["fit"], flush=True)
            assert signature(f) == r["fit"]
            out[k] = dict(
                county=c,
                shape=p.wkb_hex,
                fit=f,
                area_m2=p.area,
                layers=layers,
                shared_m=(
                    polygons[a[0]].boundary.intersection(polygons[a[1]].boundary).length
                    if len(a) == 2
                    else None
                ),
            )
    save(W / "unverified", out)


def cleanup():
    from snowrecon_extension119 import MARK, remove

    assert (
        W.parent == ROOT / ".west"
        and W.name == "rec121"
        and not W.is_symlink()
        and (W / "marker").is_file()
    )
    log = read(D / "disk.json")
    log["before_cleanup"] = df()
    (W / "marker").rename(W / MARK)
    log["freed_bytes"] = remove(W)
    log["after_cleanup"] = df()
    log["total_bytes"] = sum(v["bytes"] for v in log["requests"])
    save(D / "disk.json", log)
