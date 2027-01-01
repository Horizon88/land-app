"""Separate the original property approach from the nearest road to the native stop."""

from snowrecon_o19_114 import (
    D,
    W,
    read,
    save,
    stage,
    clean,
    patch,
    site,
    old,
    r,
    sh,
    transform,
    edge,
    xy,
    inv,
    shapes,
    pair,
    ids,
    queue,
    A,
    base,
    sys,
)
import snowrecon_ravalli_sources112 as src
import re

ps = {k: v for k, v in shapes().items() if k in pair}


def maps():
    with patch.multiple(old, D=D, p=sh.union_all(list(ps.values())), xy=xy):
        old.maps()


def land():
    with patch.multiple(
        site,
        D=D,
        stage=stage,
        clean=clean,
        ids=pair,
        polys=ps,
        q={k: transform(edge.ll, p) for k, p in ps.items()},
    ):
        site.land()


def entity():
    stage("class")
    a, b = [queue.lookup(i)[0] for i in ids[-2:]]
    assert a == b and all(a)
    text = a[0].upper()
    flags = dict(
        resource=any(
            w in text
            for w in ["TIMBER", "FOREST", "LUMBER", "RESOURCE", "WOOD PRODUCTS"]
        ),
        corporation=bool(re.search(r"\b(INC|CORP|CORPORATION|INCORPORATED)\b", text)),
        llc=bool(re.search(r"\bLLC\b", text)),
    )
    save(D / "class.json", dict(flags, block="O19-A", date=r.DAY))
    clean("class")


def permits():
    stage("permits")
    out = []
    for query in [
        '"special use permit" AND "ski" AND "Montana"',
        '"Lolo" AND "ski" AND "permit"',
        '"Bitterroot" AND "ski" AND "permit"',
    ]:
        hits = old.search(query)
        print([a for a, b in hits if re.search("ski|permit", a, re.I)][:8])
        out.append(dict(query=query, hits=len(hits)))
    save(D / "permits.json", out)
    clean("permits")


def road(original=False):
    name = "original" if original else "approach"
    sub = D / name
    sub.mkdir(exist_ok=True)
    folder = stage(name)
    pick = read(D / "stop-1.json")["best"]
    point = sh.Point(pick["bottom"])
    spatial = r.spatial

    def query(k, *args, **kwargs):
        return [] if k == "gallatin" else spatial(k, *args, **kwargs)

    a = site.approach

    def run():
        with patch.multiple(
            a, D=folder, stage=lambda _: folder, parcels=lambda: p
        ), patch.object(r, "spatial", query):
            a.road()

    if original:
        geo = read(D / "basin/upper-polygons.json")
        p = transform(
            edge.xy,
            sh.union_all([sh.geometry.shape(geo[k]) for k in ["03a", "10", "15"]]),
        )
        run()
    else:
        p = transform(edge.xy, point)
        build = a.w.build_graph
        with patch.object(
            a.w,
            "build_graph",
            lambda rows, p, m: build(rows, site.SimpleNamespace(boundary=p), m),
        ):
            run()
    roads = read(folder / "roads.json")
    save(sub / "roads.json", roads)
    gap = transform(xy, sh.LineString([point, roads["segments"][0]["line"][0]]))
    print(name, gap.length, roads["length_m"])
    covers = {k: transform(xy, transform(edge.ll, v)) for k, v in shapes().items()}
    save(
        sub / "site.json",
        dict(
            connector=list(transform(inv, gap).coords),
            length_m=gap.length,
            on_lots={k: v.intersection(gap).length for k, v in covers.items()},
            outside_pair_m=gap.difference(
                sh.union_all([covers[i] for i in pair])
            ).length,
        ),
    )
    clean(name)


def original():
    road(True)


def rights():
    for name in ["original", "approach"]:
        sub = D / name
        label = name + "rights"
        with patch.multiple(
            src,
            D=sub,
            prior=sub,
            xy=xy,
            stage=lambda _: stage(label),
            clean=lambda _: clean(label),
        ):
            src.roads()


def crossings():
    stage("crossing")
    line = sh.LineString(read(D / "approach/site.json")["connector"])
    hits = r.spatial(
        "Connector cadastral geometry",
        r.idaho.SOURCE["MT"][0],
        "PARCELID",
        line.buffer(0.00005).bounds,
    )
    gap = transform(xy, line)
    out = []
    for geom, attr in hits or []:
        p = transform(xy, sh.make_valid(geom))
        hit = p.intersection(gap)
        if hit.length <= 0:
            continue
        parcel = attr["PARCELID"]
        block = None
        if parcel in ids:
            block = "O19-A"
        elif parcel and parcel != "99999999999999999":
            other = queue.lookup(parcel)
            if other and all(other[0]):
                block = "O19-A" if other[0] == queue.lookup(ids[-1])[0] else "different"
        out.append(
            dict(
                length_m=hit.length,
                block=block,
                public_right="no_record_found",
                winter="unknown",
            )
        )
    print(out)
    save(
        D / "crossing.json",
        dict(parts=out, coverage_m=gap.length, available=hits is not None),
    )
    clean("crossing")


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
    assert len(hits) == 1
    stage("operating")
    g = hits[0]
    pt = g.representative_point()
    raw = old.get(
        "Operating representative point",
        old.access.c.url,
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
    target = queue.lookup(ids[-1])[0]
    checks = []
    for row in json.loads(raw)["features"] if raw else []:
        k = row["attributes"]["PARCELID"]
        if k and k != "99999999999999999":
            v = queue.lookup(k)
            if v:
                checks.append(
                    dict(
                        entity=v[0][0] == target[0] if v[0][0] else None,
                        mail=v[0][1:] == target[1:] if all(v[0][1:]) else None,
                    )
                )
    save(
        D / "operator-check.json",
        dict(geom=g.geom_type, checks=checks, base="unresolved"),
    )
    clean("operating")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
