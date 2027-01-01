"""Report checks on the Ravalli addition. Never persist cadastral identities."""

import csv, io, sys, json
from types import SimpleNamespace
import snowrecon_mt96_access as approach
from snowrecon_mtqueue111 import (
    D,
    shapes,
    read,
    save,
    stage,
    clean,
    r,
    base,
    patch,
    transform,
    edge,
    sh,
    lookup,
)

site = read(D / "stop-105.json")
ids = site["lots"]
polys = {k: shapes("extra")[k] for k in ids}
q = {k: transform(edge.ll, p) for k, p in polys.items()}


def resort():
    stage("control")
    refs = ["25033610101010000", "25033611101010000", "25033614101010000"]
    rows = {k: lookup(k) for k in refs + ids}
    assert all(rows.values()) and all(all(v[0]) for v in rows.values())
    assert len({rows[k][0] for k in ids}) == 1
    operators = r.idaho.old.operating()
    areas = [p for _, p in r.idaho.maps()]
    url = "https://www.irs.gov/pub/irs-soi/eo_mt.csv"
    raw = base.meter.fetch("IRS exempt organizations", url)
    irs = (
        {
            r.idaho.norm(x["NAME"])
            for x in csv.DictReader(io.StringIO(raw.decode("latin1")))
            if x.get("NAME")
        }
        if raw
        else set()
    )
    out = {}
    for k in ids:
        identity, g, flags = rows[k]
        p = transform(edge.xy, sh.geometry.shape(g))
        out[k] = dict(
            flags,
            operating_match=identity[0] in operators,
            inside=any(p.intersection(a).area > 0 for a in areas if a.intersects(p)),
            reference_entity=any(rows[j][0][0] == identity[0] for j in refs),
            reference_mailing=any(rows[j][0][1:] == identity[1:] for j in refs),
            irs=identity[0] in irs if irs else None,
        )
    save(
        D / "control.json",
        dict(
            lots=out,
            areas=len(areas),
            operators=len(operators),
            irs=len(irs),
            url=url,
            indirect="unresolved",
            references=refs,
        ),
    )
    print(out, flush=True)
    clean("control")


def land():
    with patch.multiple(approach, D=D, stage=stage, lots=lambda: polys, ids=ids):
        approach.land()
    sales = r.sale(q)
    for row in sales:
        row["within250_m"] = {i: len(v) for i, v in row["within250_m"].items()}
    save(D / "listings.json", sales)
    clean("title")


def roads():
    folder = stage("roads")
    point = sh.Point(site["best"]["bottom"])
    build = approach.w.build_graph
    projection = approach.a.proj(32611)
    spatial = r.spatial

    def query(k, *args, **kwargs):
        return [] if k == "gallatin" else spatial(k, *args, **kwargs)

    with patch.object(
        approach.w,
        "build_graph",
        lambda rows, p, m: build(rows, SimpleNamespace(boundary=p), m),
    ), patch.object(approach.a, "proj", lambda _: projection), patch.object(
        r, "spatial", query
    ), patch.multiple(
        approach,
        D=folder,
        stage=lambda _: folder,
        parcels=lambda: transform(edge.xy, point),
    ):
        approach.road()
    save(D / "roads.json", read(folder / "roads.json"))
    clean("roads")


def overlay():
    from snowrecon_mtqueue111 import b

    site_map = read(D / "site.json")
    paths = read(D / "route-105.json")["paths"]
    area = sh.geometry.shape(read(D / "title.json")["MT"]["geometry"])
    proj = approach.a.proj(32611)[0]
    pair = sh.union_all(
        [polys[k] for k, v in site_map["sections"].items() if v["return_m"]]
    )
    assert pair.geom_type == "Polygon"
    lines = dict(
        paths, summit=site_map["summit"], connector=dict(polyline=site_map["connector"])
    )
    lengths = {
        k: transform(proj, sh.LineString(v["polyline"]).intersection(area)).length
        for k, v in lines.items()
    }
    stage("survey")
    cos = {}
    for k in ids:
        raw = base.meter.fetch(
            "DNRC survey flag",
            r.idaho.SOURCE["MT"][0] + "/query",
            dict(
                f="json",
                where="PARCELID='" + k + "'",
                outFields="CertificateOfSurvey",
                returnGeometry="false",
            ),
            method="POST",
        )
        rows = json.loads(raw).get("features", []) if raw else []
        cos[k] = (
            bool(rows[0]["attributes"].get("CertificateOfSurvey"))
            if len(rows) == 1
            else None
        )
    clean("survey")
    save(
        D / "overlay.json",
        dict(
            pair_fit=b.prev.fit(pair),
            survey=cos,
            lengths=lengths,
            share_pct=100
            * read(D / "title.json")["MT"]["area_m2"]
            / sh.union_all(list(polys.values())).area,
        ),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
