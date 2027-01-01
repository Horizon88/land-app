from prepare113 import *


def ring():
    lots = {i: sh.from_wkb(g) for i, g in read(W / "sgid113").items()}
    p = sh.union_all(list(lots.values()))
    u = read("data/snowrecon_us_blocks_ut_nv_id/adjacency.json")["lots"][anchor]["url"]
    result = {i: [] for i in lots}
    # Geometry and public parcel keys only. Never request local identity in a batch.
    fs = query(
        u,
        "PARCEL_ID",
        "1=1",
        True,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, p.buffer(1).bounds)),
        inSR=32612,
        outSR=32612,
        geometryPrecision=4,
    )
    rows = [(f["attributes"], sh.make_valid(s.geometry(f["geometry"]))) for f in fs]
    assert all(
        any(a["PARCEL_ID"] == i and g.equals(lots[i]) for a, g in rows) for i in lots
    )
    print(len(rows), flush=True)
    for a, g in rows:
        i = a["PARCEL_ID"] or ""
        if i in lots:
            continue
        for j, h in lots.items():
            if g.distance(h) > 0.01:
                continue
            result[j].append(
                dict(
                    lot=i if re.fullmatch(r"\d\d-\d{4}-\d{4}", i) else "unidentified",
                    edge_m=h.boundary.intersection(g.boundary).length,
                    overlap_m2=h.intersection(g).area,
                    gap_m=g.distance(h),
                )
            )
    write(D / "ring.json", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        ring()
