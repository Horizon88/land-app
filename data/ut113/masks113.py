from prepare113 import *
import block112


def filtered(url, p, col):
    key = next(k for k, (v, _) in SERVICES.items() if v == url)
    path = W / (key + "113")
    if path.exists():
        return [(a, sh.from_wkb(g)) for a, g in read(path)]
    if key == "state":
        from grid import load

        rows = []
        for file in Path(".west/ut71").glob("state-*.wkb.gz"):
            for value, wkb in load(file)["rows"]:
                g = sh.make_valid(sh.from_wkb(wkb))
                if g.intersects(p):
                    rows.append(({col: value}, g.intersection(p)))
        return rows
    print(key, flush=True)
    ids = fetch(
        url + "/query",
        params=dict(
            f="json",
            geometry=",".join(map(str, p.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=32612,
            returnIdsOnly="true",
            where="1=1",
        ),
    ).json()
    if "objectIds" not in ids:
        raise ValueError(ids.get("error", {}).get("code"))
    print(key, len(ids["objectIds"]), flush=True)
    rows = []
    for j in range(0, len(ids["objectIds"]), 10):
        q = fetch(
            url + "/query",
            params=dict(
                f="json",
                objectIds=",".join(map(str, ids["objectIds"][j : j + 10])),
                outFields=col,
                returnGeometry="true",
                outSR=32612,
            ),
        ).json()
        if "features" not in q:
            raise ValueError(q.get("error", {}).get("code"))
        rows.extend(
            (v["attributes"], sh.make_valid(s.geometry(v["geometry"])).intersection(p))
            for v in q["features"]
        )
    assert len(rows) == len(ids["objectIds"])
    write(path, [(a, g.wkb_hex) for a, g in rows])
    return rows


if __name__ == "__main__":
    p = sh.union_all([sh.from_wkb(g) for g in read(W / "sgid113").values()])
    with patch.object(edges.requests, "request", guard102), patch.object(
        block112, "shapes", filtered
    ):
        layers = masks(p)
        write(W / "masks113", {i: g.wkb_hex for i, g in layers.items()})
