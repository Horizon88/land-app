from block114 import *
import re


def ring(group, keys):
    c = keys[0].split("|")[1]
    if c == "Wasatch":
        return
    raw = {i: sh.from_wkb(g) for i, g in read(W / group / "geo").items()}
    u = load("../snowrecon_us_blocks_ut_nv_id/adjacency")["lots"][group]["url"]
    p = sh.union_all(list(raw.values()))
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
    rows = [
        (f["attributes"]["PARCEL_ID"] or "", sh.make_valid(s.geometry(f["geometry"])))
        for f in fs
        if f.get("geometry")
    ]
    assert all(any(i == j and g.equals(h) for j, h in rows) for i, g in raw.items())
    checks = []
    pool = {}
    for j, g in rows:
        if j in raw:
            continue
        for i, h in raw.items():
            if g.distance(h) > 0.01:
                continue
            valid = bool(re.fullmatch("[0-9-]+", j))
            edge = g.boundary.intersection(h.boundary).length
            checks.append(
                dict(
                    part=i,
                    lot=j if valid else "unknown",
                    edge_m=edge,
                    overlap_m2=g.intersection(h).area,
                    gap_m=g.distance(h),
                )
            )
            if valid and edge > 0:
                pool[j] = g
    targets = {**raw, **pool}
    if c == "Weber":
        for i in load("../ut108/review")["excluded"]["Weber #481/#496"]:
            targets[i] = None
    with ThreadPoolExecutor(3) as workers:
        people = dict(
            zip(targets, workers.map(lambda i: identify(c, i, targets[i]), targets))
        )

    def compare(i, j):
        x, y = people.get(i), people.get(j)
        if not (x and y and all(x) and all(y)):
            return "unknown"
        return "same_block" if x == y else "other"

    for v in checks:
        v["relation"] = compare(v["part"], v["lot"]) if v["edge_m"] > 0 else "zero edge"
    refs = (
        load("../ut108/review")["excluded"]["Weber #481/#496"] if c == "Weber" else []
    )
    write(
        D / (group + "-ring.json"),
        dict(
            edges=checks,
            exclusion_comparisons={i: [compare(i, j) for j in refs] for i in raw},
        ),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for group, keys in jobs().items():
            if group in sys.argv:
                ring(group, keys)
