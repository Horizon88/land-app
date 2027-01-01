from grid114 import *


def run(a):
    checks = read(D / (a + "-ring.json"))["edges"]
    ids = sorted({r["lot"] for r in checks if r["relation"] == "same_block"})
    if not ids:
        return
    fs = edges.query(
        "Weber",
        where=s.ut63.clause(ids),
        outFields="PARCEL_ID",
        returnGeometry="true",
        outSR=32612,
        geometryPrecision=4,
    )["features"]
    original = {i: sh.from_wkb(v) for i, v in read(W / a / "kept").items()}
    raw = {}
    for i in ids:
        pieces = [
            sh.make_valid(s.geometry(f["geometry"]))
            for f in fs
            if f["attributes"]["PARCEL_ID"] == i
        ]
        raw[i] = sh.union_all(
            [
                g
                for g in pieces
                if any(
                    v.boundary.intersection(g.boundary).length > 0
                    for v in original.values()
                )
            ]
        )
        assert not raw[i].is_empty
    p = sh.union_all(list(raw.values()))
    scratch = W / (a + "-add")
    scratch.mkdir(exist_ok=True)

    def coverage(u, box, col):
        with patch.object(masks113, "W", scratch):
            rows = masks113.filtered(u, box, col)
        if p.difference(sh.union_all([h for _, h in rows])).area >= 0.1:
            return shapes(u, box, col)
        return rows

    with patch.object(block112, "shapes", coverage):
        layers = masks(p)
    out = {}
    for i, g in raw.items():
        h, cuts = shared.permitted_footprint(g, layers)
        out[i] = dict(
            raw_m2=g.area,
            retained_m2=h.area,
            checks=cuts,
            edges={
                k: v.boundary.intersection(h.boundary).length
                for k, v in original.items()
            },
            status="unmeasured · native replay cap",
        )
    write(D / (a + "-add.json"), out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run(sys.argv[1])
