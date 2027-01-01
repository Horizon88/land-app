from check115 import *


def ring():
    raw = {i: sh.from_wkb(v) for i, v in read(W / "raw").items()}
    target = identify("Weber", pair[0], None)
    assert target and all(target)
    pool = {}
    out = []
    for i in adds:
        p = raw[i]
        fs = edges.query(
            "Weber",
            where="1=1",
            outFields="PARCEL_ID",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, p.buffer(1).bounds)),
            inSR=32612,
            outSR=32612,
            geometryPrecision=4,
            returnGeometry="true",
        )
        assert not fs.get("exceededTransferLimit")
        for f in fs["features"]:
            j = f["attributes"]["PARCEL_ID"] or ""
            if j in ids or not f.get("geometry"):
                continue
            g = sh.make_valid(s.geometry(f["geometry"]))
            if p.distance(g) > 0.01:
                continue
            length = p.boundary.intersection(g.boundary).length
            valid = bool(re.fullmatch("[0-9]+", j))
            if valid and length > 0 and j != "230070009":
                pool[j] = g
            out.append(
                dict(
                    part=i,
                    lot=j if valid else "unknown",
                    edge_m=length,
                    gap_m=p.distance(g),
                    overlap_m2=p.intersection(g).area,
                )
            )

    def relation(i):
        return compare(target, identify("Weber", i, pool[i]))

    with ThreadPoolExecutor(3) as workers:
        statuses = dict(zip(pool, workers.map(relation, pool)))
    for v in out:
        v["relation"] = (
            statuses.get(v["lot"], "unknown") if v["edge_m"] > 0 else "zero edge"
        )
    save("ring", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        ring()
