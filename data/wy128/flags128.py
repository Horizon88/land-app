from screen128 import *
from snowrecon_carbon86 import MS


def check():
    gs = geos()
    values = defaultdict(list)
    for j in range(0, len(gs), 20):
        ids = sorted(gs)[j : j + 20]
        r = query(
            "values" + str(j),
            b.URL + "/query",
            dict(
                where="parcelnb IN (" + ",".join("'" + i + "'" for i in ids) + ")",
                outFields="parcelnb,actualvalu",
                returnGeometry="false",
                f="json",
            ),
        )
        if r:
            for x in r.json()["features"]:
                a = x["attributes"]
                if a.get("actualvalu") is not None:
                    values[b.pid(a)].append(a["actualvalu"])
    ski = read(
        next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    )
    polys = [
        transform(edge.xy, sh.make_valid(sh.geometry.shape(x["geometry"])))
        for x in ski["features"]
        if x["geometry"]
        and x["properties"].get("status") == "operating"
        and sh.geometry.shape(x["geometry"]).intersects(sh.box(-113, 40, -104, 46))
    ]
    tree = sh.STRtree(polys)
    result = {}
    for i, g in gs.items():
        result[i] = dict(
            high_value=max(values[i]) >= 1000000 if values[i] else None,
            building=None,
            operating_m=g.distance(polys[tree.nearest(g)]),
            control="unresolved",
        )
    m.save("flags", result)
    for n in range(22):
        rec = read(m.W / ("sma" + str(n)))
        lots = rec["lots"]
        bounds = transform(edge.ll, sh.union_all([gs[i] for i in lots])).bounds
        r = query(
            "buildings" + str(n),
            MS + "/query",
            dict(
                f="geojson",
                geometry=",".join(map(str, bounds)),
                inSR=4326,
                outSR=4326,
                geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects",
                outFields="OBJECTID",
            ),
        )
        if r:
            d = r.json()
            shapes = [
                transform(edge.xy, sh.geometry.shape(x["geometry"]))
                for x in d["features"]
                if x.get("geometry")
            ]
            for i in lots:
                result[i]["building"] = (
                    True if any(g.intersects(gs[i]) for g in shapes) else None
                )
            m.save("flags", result)


if __name__ == "__main__":
    check()
