"""Scoped public-source checks on the capacity-first O19-A footprint."""

from snowrecon_o19_115 import (
    D,
    W,
    P,
    read,
    save,
    patch,
    old,
    r,
    queue,
    stage,
    clean,
    sh,
    transform,
    edge,
    xy,
    base,
    sys,
    retry,
    json,
)
from snowrecon_block115 import mapping, shapes
from snowrecon_access115 import layer, now
import snowrecon_o19_public114 as pub
import re

lots = read(D / "stop-2.json")["lots"]
keys = mapping()
ps = {k: shapes()[k] for k in lots}
p = sh.union_all(list(ps.values()))
geo = transform(edge.ll, p)
bounds = geo.buffer(0.0002).bounds


def control():
    codes = [keys[k] for k in lots]

    def redact(path, v):
        v.pop("references")
        v["lots"] = {label: v["lots"][keys[label]] for label in lots}
        save(path, v)

    with patch.multiple(
        old.site, D=D, ids=codes, save=redact, stage=stage, clean=clean
    ):
        old.site.resort()


def maps():
    with patch.multiple(pub, D=D, ps=ps, stage=stage, clean=clean):
        pub.maps()
    operating()


def land():
    with patch.multiple(pub, D=D, stage=stage, clean=clean, ps=ps, pair=lots):
        pub.land()


def overlay():
    stage("overlay")
    tracks = read(D / "route-2.json")["paths"]
    tracks["summit"] = read(D / "high-2.json")["summit"]
    layers = read(old.prior.parent / "site93/park-title.json")["inputs"]
    defs = {
        k: (layers[k]["url"], layers[k]["fields"])
        for k in ["exchange", "acq", "mlr", "row"]
    }
    defs.update(
        {
            "MSDI": r.c.maps()["state"],
            "NCED": r.ce_source(),
            "MTNHP": r.c.maps()["mtlegacy"],
            "PAD": r.c.maps()["pad"],
            "historic": (r.st.HIST, "CSE_DISP"),
            "county": (
                old.old.county + "Conservation_Easements/FeatureServer/0",
                "OBJECTID",
            ),
            "plats": (old.old.county + "Subdivision_Plats/FeatureServer/0", "OBJECTID"),
            "amended": (
                old.old.county + "Amended_Subdivision_Plats/FeatureServer/0",
                "OBJECTID",
            ),
        }
    )
    out = {}
    for key, (url, cols) in defs.items():
        hits, info = layer(
            key, url, cols, bounds, "Category='Easement'" if key == "PAD" else "1=1"
        )
        if hits is not None:
            g = sh.union_all([transform(edge.xy, x) for x, _ in hits])
            info["lot_m2"] = {k: q.intersection(g).area for k, q in ps.items()}
            info["boundary_m"] = {
                k: q.boundary.intersection(g).length for k, q in ps.items()
            }
            info["route_m"] = {
                k: transform(
                    xy, sh.LineString(v["polyline"]).intersection(transform(edge.ll, g))
                ).length
                for k, v in tracks.items()
            }
        out[key] = info
        print(key, info.get("lot_m2"))
        save(D / "overlay.json", out)
    clean("overlay")


def search():
    stage("search")
    results = []
    for q in [
        '"Bitterroot" AND "MVUM" type:PDF',
        '"Lolo" AND "MVUM" type:PDF',
        '"Montana" AND "ski area" AND "permit"',
        '"ski permit" AND "USFS"',
        '"ski area" AND "special use" AND "USFS"',
        '"ski" AND "special use" AND "Montana"',
        '"Lolo" AND "special use"',
    ]:
        hits = retry(old.old.search, q)
        print(q, [(a, v) for a, v in hits if re.search("ski|mvum|permit", a, re.I)][:6])
        results.append(dict(query=q, hits=len(hits), at=now()))
    save(D / "search.json", results)
    clean("search")


def operating():
    import json
    from pathlib import Path

    area = transform(xy, transform(edge.ll, sh.union_all(list(ps.values()))))
    path = (
        Path.home()
        / ".cache/snowrecon/openskimap"
        / (read(D / "ski.json")["ski_areas"]["sha256"] + ".geojson")
    )
    hits = []
    for line in path.open("rb"):
        if not line.startswith(b'{"geometry"') or b"-11" not in line:
            continue
        f = json.loads(line.rstrip(b",\r\n"))
        if not f["geometry"] or f["properties"].get("status") != "operating":
            continue
        g = sh.force_2d(sh.geometry.shape(f["geometry"]))
        if (
            g.intersects(sh.box(-115, 45, -113, 47))
            and area.distance(transform(xy, sh.make_valid(g))) <= 25000
        ):
            hits.append(g)
    assert len(hits) == read(D / "ski.json")["ski_areas"]["within25"]
    stage("operating")
    target = queue.lookup(keys["15"])[0]
    info = []
    for g in hits:
        pt = g.representative_point()
        raw = retry(
            old.old.get,
            "Operating reference",
            old.old.access.c.url,
            dict(
                geometry=f"{pt.x},{pt.y}",
                geometryType="esriGeometryPoint",
                spatialRel="esriSpatialRelIntersects",
                inSR=4326,
                f="json",
                outFields="PARCELID",
                returnGeometry="false",
            ),
        )
        checks = []
        for row in json.loads(raw)["features"] if raw else []:
            k = row["attributes"]["PARCELID"]
            if k and k != "9" * 17:
                rec = retry(queue.lookup, k)
                if rec:
                    checks.append(
                        dict(
                            entity=rec[0][0] == target[0] if rec[0][0] else None,
                            mail=rec[0][1:] == target[1:] if all(rec[0][1:]) else None,
                        )
                    )
        info.append(
            dict(
                distance_m=area.distance(transform(xy, g)),
                checks=checks,
                actual_base="unresolved",
            )
        )
    save(D / "operator-check.json", info)
    clean("operating")


def supplemental():
    stage("supplement")
    report = read(D / "overlay.json")
    tracks = read(D / "route-2.json")["paths"]
    tracks["summit"] = read(D / "high-2.json")["summit"]
    for k in ["county", "plats", "amended", "USFS grants"]:
        url = (report.get(k) or read(D / "layers.json")[k])["url"]
        meta = retry(r.data, k + " fields", url, dict(f="json"))
        if not meta:
            continue
        fields = meta.get("objectIdField", "*")
        print(k, fields)
        hits, info = layer(k, url, fields, bounds)
        if hits is not None:
            g = sh.union_all([transform(edge.xy, x) for x, _ in hits])
            info.update(
                lot_m2={key: q.intersection(g).area for key, q in ps.items()},
                boundary_m={
                    key: q.boundary.intersection(g).length for key, q in ps.items()
                },
                route_m={
                    key: transform(
                        xy,
                        sh.LineString(v["polyline"]).intersection(
                            transform(edge.ll, g)
                        ),
                    ).length
                    for key, v in tracks.items()
                },
            )
        print(k, info)
        report[k] = info
    save(D / "overlay.json", report)
    for q in [
        '"land patents" AND "Montana"',
        '"GLO" AND "patents" AND "BLM"',
        '"special use" AND "ski" AND "boundary"',
        '"Bitterroot" AND "motor vehicle use map"',
        '"Lolo" AND "motor vehicle use map"',
    ]:
        hits = retry(old.old.search, q)
        print(
            q,
            [
                (a, v)
                for a, v in hits
                if re.search("patent|bitterroot|lolo|ski", a, re.I)
            ][:5],
        )
    clean("supplement")


def permit():
    stage("permit")
    url = "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer"
    meta = retry(r.data, "Permit layer fields", url, dict(f="json"))
    print(meta.get("layers"), meta.get("fullExtent"))
    region = transform(old.inv, transform(xy, geo).buffer(25000)).bounds
    out = []
    for record in meta.get("layers", []):
        u = url + "/" + str(record["id"])
        description = retry(r.data, "Permit polygon metadata", u, dict(f="json"))
        print(description["extent"])
        hits, entry = layer("Permit boundary", u, description["objectIdField"], region)
        entry.update(
            extent=description["extent"],
            hits=len(hits) if hits is not None else None,
            distance_m=min(
                (
                    transform(xy, geo).distance(transform(xy, g.boundary))
                    for g, _ in hits or []
                ),
                default=None,
            ),
        )
        out.append(entry)
    save(D / "permit.json", out)
    clean("permit")


def patents():
    stage("glo")
    from snowrecon_glo import snapshot

    source = read(old.prior.parent / "site93/park-title.json")["inputs"]["plss"]
    hits, info = layer("BLM sections", source["url"], source["fields"], bounds)
    snap = snapshot()
    sections = {
        ("MT20" + t + rg + "0SN" + str(int(sec)).zfill(2) + "0")
        for v in snap["cases"].values()
        for pm, t, rg, sec in v.get("sections", [])
        if pm == "Montana PM" and sec.isdigit()
    }
    for label, q in ps.items():
        codes = {
            a["FRSTDIVID"]
            for g, a in hits
            if q.intersection(transform(edge.xy, g)).area > 0
        }
        assert codes and all(k.startswith("MT20") for k in codes)
        info[label] = dict(sections=len(codes), archive_matches=len(codes & sections))
    info.update(
        snapshot=snap["checked_on"], deed_limits="unknown", portal="prior HTTP 401"
    )
    print(info)
    save(D / "patents.json", info)
    clean("glo")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
