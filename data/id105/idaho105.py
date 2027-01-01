"""Replay the held features in a single county export, including their adjoining lots."""

from strips import *
from rule105 import permitted_footprint
from source102 import one

D = Path("data/id105")
cards = read(Path("data/id102/review.json"))["cards"]


def fetch(c, ids):
    url = next(u for k, u, s, b in jobs() if k == c)
    meta = edges.get(url, params={"f": "json"}).json()
    oid = next(f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
    fs = api(
        url,
        objectIds=",".join(map(str, ids)),
        outFields=oid,
        outSR=4326,
        geometryPrecision=7,
        returnGeometry="true",
        f="geojson",
    )["features"]
    result = {
        int(f["properties"][oid]): polygon(
            transform(xy, sh.geometry.shape(f["geometry"]))
        )
        for f in fs
        if f["geometry"]
    }
    assert result.keys() == set(map(int, ids))
    return result


def export(c):
    keys = {i for b in cards if b["county"] == c for i in b["parts"]}
    keys.update(
        n["feature"]
        for b in cards
        if b["county"] == c
        for r in b["lots"].values()
        for n in r["neighbours"]
    )
    path = W / (c + ".replay")
    if not path.exists():
        write(path, {i: g.wkb_hex for i, g in fetch(c, sorted(keys)).items()})


def masks(p, layers):
    b = p.envelope.buffer(2).envelope
    return {
        k: b.difference(cut(t, b)) if k == "idl" else cut(t, b)
        for k, t in layers.items()
    }


def run():
    names = sorted({b["county"] for b in cards})
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(export, names))
        list(pool.map(one, [j for j in jobs() if j[0].startswith(("sma", "idl"))]))
    fee, _, tribe = edge.layers("id")
    for reg, cs in REGIONS.items():
        tag = reg.split()[0]
        if not set(names) & set(cs):
            continue
        layers = {
            "fee": fee,
            "tribal": tribe,
            **{k: tree(g for i, g in rows(k + tag)) for k in ("idl", "sma")},
        }
        for c in set(names) & set(cs):
            path = W / (c + ".depths")
            if path.exists():
                continue
            geo = {i: sh.from_wkb(h) for i, h in read(W / (c + ".replay")).items()}
            out = {}
            for b in cards:
                if b["county"] != c:
                    continue
                for i, r in b["lots"].items():
                    p = geo[i]
                    q, d = permitted_footprint(p, masks(p, layers))
                    out[i] = dict(
                        sources=d,
                        kept_m2=q.area,
                        original_m2=p.area,
                        neighbours=len(r["neighbours"]),
                        max_change_m=max(
                            abs(x["depth_m"] - r["cuts"][k]["depth_m"])
                            for k, x in d.items()
                        ),
                    )
            write(path, out)
            print(c, len(out), max(r["max_change_m"] for r in out.values()), flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
