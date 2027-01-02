"""Compare parcel tuples with public operating-area references. Never serialize tuples."""

from layers124 import *


def operating(service, cols, g, z):
    params = dict(where="1=1", outFields=cols, returnGeometry="true", **envelope(g, z))
    offset = 0
    while True:
        data = get(
            service + "/query", resultOffset=offset, resultRecordCount=500, **params
        )
        yield from data["features"]
        if not data.get("exceededTransferLimit"):
            break
        assert data["features"] and offset < 10000
        offset += len(data["features"])


def run():
    a = read("data/snowrecon_us_rank61/sites.json")[ad.A]["rule10"]
    out = m.load("comparison") if (m.D / "comparison.json").exists() else {}
    for z, service, cols, parse, field, members in [
        (32612, tax, columns, taxkey, "Parcel", sorted(set(ids) | set(m.load("cuts")))),
        (32611, ad.ADAMS, ad.FIELDS, ad.record, "PARCEL_ID", ad.TRIPLE.split("+")),
    ]:
        if (
            z == 32611
            and (m.D / "comparison.json").exists()
            and "32611" in m.load("comparison")
        ):
            out[str(z)] = m.load("comparison")[str(z)]
            m.save("comparison", out)
            continue
        site = sh.union_all([g for k, zone, g in layouts() if z == zone])
        records = query(
            service,
            where=field + " IN (" + ",".join(map(repr, members)) + ")",
            outFields=cols,
            returnGeometry="false",
        )
        sites = {
            i: {parse(v["attributes"]) for v in records if v["attributes"][field] == i}
            for i in members
        }
        refs = set()
        groups = 0
        unavailable = 0
        operators = set()
        path = next(
            (Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
        )
        for line in path.open("rb"):
            if not line.startswith(b'{"geometry"'):
                continue
            obj = json.loads(line.strip().rstrip(b","))
            p = obj["properties"]
            if p["status"] != "operating" or "Polygon" not in obj["geometry"]["type"]:
                continue
            geom = sh.geometry.shape(obj["geometry"])
            if not (-118 < geom.centroid.x < -110 and 36 < geom.centroid.y < 47):
                continue
            g = sh.make_valid(f.transform(project(z), sh.force_2d(geom)))
            if site.distance(g) > 25000:
                continue
            groups += 1
            operators.update(
                ad.norm(p.get(i)) for i in ("name", "operator") if p.get(i)
            )
            try:
                data = operating(service, cols, g, z)
                for x in data:
                    if (
                        x.get("geometry")
                        and g.intersection(
                            sh.make_valid(f.s.geometry(x["geometry"]))
                        ).area
                        > 0
                    ):
                        refs.add(parse(x["attributes"]))
            except Exception:
                unavailable += 1
        print(z, groups, len(refs), unavailable, flush=True)
        rows = {}
        for i, ts in sites.items():
            rows[i] = dict(
                complete=bool(ts) and all(all(t) for t in ts),
                operating_name_match=any(n in operators for n, _ in ts),
                term_signal=any(affiliation72.terms(n) for n, _ in ts),
                entity=any(n and n == s for n, _ in ts for s, _ in refs),
                mail=any(addr and addr == b for _, addr in ts for _, b in refs),
            )
        out[str(z)] = dict(
            source=service,
            areas=groups,
            unavailable=unavailable,
            reference_count=len(refs),
            full=sum(bool(n and a) for n, a in refs),
            lots=rows,
        )
        m.save("comparison", out)


if __name__ == "__main__":
    with live():
        run()
