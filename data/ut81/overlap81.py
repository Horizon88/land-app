from aff81 import *
from snowrecon_rank_mt55 import width


def check():
    geom = dict((n, p) for n, p in operating().values())["Powder Mountain Ski Resort"]
    p = transform(project(4326, 32612), geom)
    target = identity(
        county(where="tax_id IN ('16-014-0002','160140002')", returnGeometry="false")[
            0
        ]["properties"]
    )
    rows = county(
        where="1=1",
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        geometry=",".join(map(str, geom.bounds)),
        spatialRel="esriSpatialRelIntersects",
        returnGeometry="true",
    )
    evidence = []
    matches = []
    for f in rows:
        if identity(f["properties"]) != target:
            continue
        q = transform(
            project(4326, 32612), sh.make_valid(sh.geometry.shape(f["geometry"]))
        )
        cut = p.intersection(q)
        if cut.area > 0:
            matches.append(cut)
            evidence.append(
                dict(
                    block_member=f["properties"]["tax_id"].replace("-", "")
                    in [i.replace("-", "") for i in cache_ids()],
                    area_m2=cut.area,
                    width_m=width(cut),
                    share_pct=cut.area / q.area * 100,
                )
            )
    for kind in ["lifts", "runs"]:
        features = []
        for line in (
            Path.home() / ".cache/snowrecon/honshu-retry" / (kind + ".geojson")
        ).open("rb"):
            if not line.startswith(b'{"geometry"'):
                continue
            a = json.loads(line.rstrip(b",\n\r"))
            if a["properties"].get("status") != "operating":
                continue
            g = sh.force_2d(sh.geometry.shape(a["geometry"]))
            if not g.intersects(geom.envelope):
                continue
            features.append(transform(project(4326, 32612), g))
        for item, cut in zip(evidence, matches):
            clipped = [g.intersection(cut) for g in features if cut.intersects(g)]
            item[kind] = dict(count=len(clipped), length_m=sh.union_all(clipped).length)
    print(evidence)
    save("overlap", evidence)


if __name__ == "__main__":
    check()
