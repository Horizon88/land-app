"""Test actual operating run intersections as well as the broader ski area references."""

from alternate94 import *
from flags78 import CACHE


def run():
    ids = ["16-012-0001", "16-012-0004"]
    hits = county(
        where="tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")",
        returnGeometry="false",
    )
    targets = [identity(x["properties"]) for x in hits]
    assert len(targets) == 2 and len(set(targets)) == 1 and all(targets[0])
    names = ["Snowbasin", "Powder Mountain", "Cherry Peak", "Beaver Mountain"]
    runs = defaultdict(list)
    for line in (CACHE.parent / "honshu-retry/runs.geojson").open("rb"):
        if not line.startswith(b'{"geometry"') or not any(
            n.encode() in line for n in names
        ):
            continue
        f = json.loads(line.rstrip(b",\r\n"))
        if f["properties"].get("status") != "operating":
            continue
        for a in f["properties"].get("skiAreas") or []:
            for n in names:
                if n in str(a["properties"].get("name")):
                    runs[n].append(
                        sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"])))
                    )
    assert set(runs) == set(names)
    geo = get_geo("Cache", ids)
    result = {}
    for n, gs in runs.items():
        p = sh.geometry.GeometryCollection(gs)
        tree = sh.STRtree(gs)
        q = transform(project(4326, 32612), p)
        row = dict(runs=len(gs), gap_m={i: q.distance(g) for i, g in geo.items()})
        for c in (["Cache", "Weber"] if n in names[:2] else ["Cache"]):
            kw = dict(
                where="1=1",
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, p.bounds)),
                inSR=4326,
                outSR=4326,
                returnGeometry="true",
            )
            records = []
            if c == "Cache":
                data = county(**{k: v for k, v in kw.items() if k != "outSR"})
                for f in data:
                    if (
                        f.get("geometry")
                        and tree.query(
                            sh.make_valid(sh.geometry.shape(f["geometry"])),
                            predicate="intersects",
                        ).size
                    ):
                        records.append(identity(f["properties"]))
            else:
                data = get(
                    VIEW + "/query",
                    f="json",
                    outFields="NAME_ONE,STREET,CITY_STATE,ZIPCODE",
                    **kw
                )
                assert not data.get("exceededTransferLimit")
                for f in data["features"]:
                    if (
                        f.get("geometry")
                        and tree.query(
                            sh.make_valid(geometry(f["geometry"])),
                            predicate="intersects",
                        ).size
                    ):
                        a = f["attributes"]
                        t = ut63.tuple_key(a["STREET"], a["CITY_STATE"], a["ZIPCODE"])
                        records.append(
                            (normalize(a["NAME_ONE"] or ""), " ".join(t or ()))
                        )
            row[c] = dict(
                records=len(records),
                complete=sum(all(v) for v in records),
                entity=any(v[0] == targets[0][0] for v in records),
                mail=any(v[1] == targets[0][1] for v in records),
            )
        result[n] = row
        print(n, row, flush=True)
        safe(result)
        write(W / "runs94", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
