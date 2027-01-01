from check113 import *


def match(i):
    u, cols = urls["Wasatch"]
    p = lots[i]
    pt = p.representative_point()
    try:
        rows = query(
            u,
            oid,
            "1=1",
            True,
            geometryType="esriGeometryPoint",
            geometry=f"{pt.x},{pt.y}",
            inSR=32612,
            outSR=32612,
        )
        hits = []
        for v in rows:
            if not v.get("geometry"):
                continue
            g = sh.make_valid(s.geometry(v["geometry"]))
            if g.intersection(p).area >= 0.99 * max(g.area, p.area):
                hits.append(v["attributes"][oid])
        if len(hits) != 1:
            return "no unique mutual 99% join", None
        a = one(u, oid, str(hits[0]), cols)
        return token(a) if a else ("missing", None)
    except Exception as e:
        return error(e), None


if __name__ == "__main__":
    lots = {k: sh.from_wkb(g) for k, g in read(W / "sgid113").items()}
    with patch.object(edges.requests, "request", guard102):
        oid = fetch(urls["Wasatch"][0], params=dict(f="json")).json()["objectIdField"]
        run(match)
        flags(lots)
