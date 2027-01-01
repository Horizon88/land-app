"""Rebuild the selected site and access checks from the frozen Honshu evidence."""

from snowrecon_b71_r17_land import *

P18 = "docs/snowrecon_b71_r18"
P17 = "docs/snowrecon_b71_r17.json"
B = T / "lane18"
B.mkdir(exist_ok=True)


@lru_cache(None)
def before():
    return read(P17)


def audit():
    setup17()
    z = before()
    h = z["ranked"][0]
    d = z["site"]
    l = d["land"]
    for j in [h, z["single"]]:
        q = read(R / "jobs")[j]
        result = test15(A, q)
        row = z["rows"][j]
        assert fingerprint(result) == row["replay"]
        best = min(n.road.nearest(pt)["m"] for _, pt in points(result))
        assert best == row["distance"]
    gs = all_lots(A)
    ix = {h: i for i, h in enumerate(ids(gs))}
    keys = sorted(set(d["hashes"]).union(*(t["lots"] for t in l["crossed"].values())))
    selected = gs[[ix[t] for t in keys]]
    g = sh.union_all(selected)
    zone = g.envelope.buffer(0.001)
    rows = [dict(k=A, geometry=mapping(t), warnings={}) for t in selected]
    pins = report10.warnings(rows)
    assert all(l["pins"][key] == val for key, val in pins.items())
    p = CACHE / "tohoku-sweep/A10-15_02_GML.zip"
    assert hashfile(p) == l["pins"][p.name]
    parks = sh.union_all([v.local(t) for t in report10.r.vector(p, zone)])
    out = {}
    for key, x, poly, (r, m) in zip(keys, rows, selected, measure_lots(A, selected)):
        assert r["clips"] == l["lots"][key]["clips"]
        areas = x["warnings"]
        areas["A10"] = v.local(poly).intersection(parks).area
        for name in ("national", "A45", "protection"):
            areas[name] = r["clips"].get(name, {}).get("area_m2", 0)
        out[key] = dict(lot=l["lots"][key]["lot"], site=key in d["hashes"], areas=areas, **r)
    local = pickle.loads((T / ("local" + A)).read_bytes())
    if not (B / "network").exists():
        (B / "network").symlink_to(T / ("network" + A))
    short = read(W / ("risk" + h) / "short")
    write(B / "short", short)
    with patch.object(v, "T", B), patch.object(v, "load", lambda _: local), patch.object(
        v, "resorts", lambda: north15.previous.nearby(g)
    ):
        v.resort([dict(id=k, members=[mapping(t)]) for k, t in zip(keys, selected)], dest="map")
        v.routes5()
    for k, r in read(B / "map").items():
        r.pop("nearestGeometry", None)
        out[k]["mapped"] = r
    a = read(B / "routed")[0]
    for k, t in l["travel"].items():
        assert a["travel"][k] == [t["place"], t["km"]] and a["route"][k].get("metres") == t["mapped"]
    assert a["route"]["gate"]["line"] == l["route"]["line"]
    print([(r["lot"], r["mapped"]["inside"], r["mapped"]["buildings"]) for r in out.values()])
    write(B / "land", out)


if __name__ == "__main__":
    audit()
