"""Use only normalized geometry digests and public lot numbers. Preserve unmapped gaps."""

from snowrecon_b71_r17_roads import *
import snowrecon_b71_r10_report as report10


def land17():
    setup17()
    z = read(R / "order")
    h = z["ranked"][0]
    route = read(W / ("risk" + h) / "routed")[0]
    gate = route["route"]["gate"]
    d = read(R / "dossier")
    gs = all_lots(A)
    hashes = ids(gs)
    ix = {h: i for i, h in enumerate(hashes)}
    raw = gs[[ix[t] for t in d["hashes"]]]
    g = sh.union_all(raw)
    site = v.local(g)
    tree = sh.STRtree(gs)
    roads = gate["line"]
    lines = [
        sh.LineString([route["point"], roads[0]]),
        sh.LineString(roads),
        sh.LineString([roads[-1], gate["target"]]),
    ]
    crossed = {}
    for name, line in zip(["base gap", "mapped", "road gap"], lines):
        local = v.local(line)
        hits = tree.query(line, predicate="intersects")
        cut = {hashes[i]: v.local(gs[i]).intersection(local).length for i in hits}
        crossed[name] = dict(lots=cut, unplaced=local.difference(sh.union_all(v.local(gs[hits]))).length)
    near = {
        hashes[i]: site.distance(v.local(gs[i]))
        for i in tree.query(v.geo(site.buffer(5.1).envelope))
        if site.distance(v.local(gs[i])) <= 5
    }
    assert set(near) == set(d["perimeter"]) | set(d["hashes"])
    need = set(near).union(*(x["lots"] for x in crossed.values()))
    lots = {}
    hs = sorted(need)
    indices = {value: int(i) for i, value in ledger15(A)["members"].items()}
    allowed = sh.union_all([v.local(sh.geometry.shape(p)) for p in route["members"]])
    from snowrecon_b71_r10_land import windows, resorts
    from snowrecon_b71_r10_restore import pins as source_pins

    for a, (record, m) in zip(hs, measure_lots(A, gs[[ix[t] for t in hs]])):
        shape = v.local(gs[ix[a]])
        contact = site.boundary.intersection(shape.boundary).length
        lots[a] = dict(
            record,
            gap=near.get(a),
            contact=contact,
            strip=bool(m.buffer(-10).is_empty),
            state=(
                "selected"
                if a in d["hashes"]
                else (
                    "access only"
                    if a not in near
                    else (
                        "no permitted area"
                        if not m.area
                        else "no direct shared edge" if not contact else "adjoining remainder"
                    )
                )
            ),
        )
        record = lots[a]
        record.update(
            ordinal=indices.get(a),
            permittedEdge=allowed.boundary.intersection(m.boundary, grid_size=1e-6).length,
        )
        record["eligibility"] = (
            "in permitted census" if a in indices else "outside census, reason unresolved"
        )
        if a not in indices:
            for label, tree in [("prior search window", windows()), ("operating area", resorts())]:
                if len(tree.query(gs[ix[a]], predicate="intersects")):
                    record["eligibility"] = label
                    break
    file = base.verified(census()["towns"][A]["file"])
    assert hashfile(file) == ledger()["archives"][A]
    for i, (p, props) in enumerate(v.m.few.b.whole_lots(v.m.r.v.fringe.stream(file))):
        if hashes[i] in lots:
            assert ids([p])[0] == hashes[i]
            lots[hashes[i]]["lot"] = props["地番"]
    assert all("lot" in x for x in lots.values())
    write(R / "lots", lots)
    record = dict(k=A, geometry=mapping(g), warnings={})
    pins = report10.warnings([record])
    p = CACHE / "tohoku-sweep/A10-15_02_GML.zip"
    assert hashfile(p) == "01e68c7402136df86e3a4622dbcc9354ba1e168b59db38a7221f974e0f142bde"
    pins[p.name] = hashfile(p)
    pins["A45-24_02_SHP.zip"] = source_pins()["A45-24_02_SHP.zip"]
    pins[file.name] = hashfile(file)
    parks = list(report10.r.vector(p, g.envelope.buffer(0.001)))
    warnings = record["warnings"]
    warnings["A10"] = site.intersection(sh.union_all([v.local(t) for t in parks])).area
    for name, t in layers("02", g.envelope.buffer(0.001)):
        warnings[name] = site.intersection(sh.union_all(v.local(t.geometries))).area
    for t in gate["segments"]:
        t.update(source="Tohoku OSM", status="unknown")
    for t in route["route"].values():
        for segment in t.get("segments", []):
            segment["source"] = "Tohoku OSM"
    out = dict(
        lots=lots,
        raw=[mapping(t) for t in raw],
        permitted=route["members"],
        crossed=crossed,
        overlap=warnings,
        pins=pins,
        route=gate,
        travel={
            k: dict(
                place=n,
                km=km,
                mapped=route["route"][k].get("metres"),
                reason=route["route"][k].get("reason"),
                gaps=route["route"][k].get("connectors"),
            )
            for k, (n, km) in route["travel"].items()
        },
        osm=census()["osm"]["tohoku"]["sha256"],
    )
    print(len(lots), warnings, flush=True)
    write(R / "land", out)


if __name__ == "__main__":
    land17()
