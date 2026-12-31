from proxy import *
from lots import query, geometry
from snowrecon_rank_nw import TNM as PRODUCTS
from collections import Counter


def candidates():
    a = load(W / "remain.gz")
    return {
        k: sh.make_valid(
            sh.make_valid(sh.geometry.shape(g)).intersection(
                sh.make_valid(sh.geometry.shape(a[k]))
            )
        )
        for k, g in load(W / "eligible.gz").items()
    }


def run():
    geo = candidates()
    results = {}
    for k, p in geo.items():
        results[k] = proxy(p)
    dump(W / "triaged.gz", results)
    print(len(results), Counter(v["reason"] for v in results.values()), flush=True)
    print(
        [
            (k, round(v["proxy_m"]), round(v["grade_constrained_m"]))
            for k, v in sorted(results.items(), key=lambda a: rank(a[1]))[:20]
        ]
    )


def order():
    return [
        k
        for k, r in sorted(load(W / "triaged.gz").items(), key=lambda a: rank(a[1]))
        if r.get("proxy_m", 0) > 0
    ]


def discovery(job):
    i, k, p = job
    c, pid = k.split("|")
    for layer in ("ring", "tiles"):
        path = W / f"{i}.{layer}"
        if path.exists():
            continue
        try:
            if layer == "ring":
                d = query(
                    c,
                    where="1=1",
                    geometry=",".join(map(str, p.envelope.buffer(6).bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=32612,
                    spatialRel="esriSpatialRelIntersects",
                    outFields="PARCEL_ID,OWN_TYPE",
                    outSR=32612,
                    geometryPrecision=4,
                )
                rows = []
                for f in d["features"]:
                    a = f["attributes"]
                    g = sh.make_valid(geometry(f["geometry"]))
                    if p.distance(g) <= 5:
                        rows.append(
                            [
                                a["PARCEL_ID"],
                                a["OWN_TYPE"] == "Private",
                                sh.geometry.mapping(g),
                            ]
                        )
                assert any(r[0] == pid for r in rows)
                save(path, rows)
            else:
                d = get(
                    PRODUCTS,
                    params=dict(
                        datasets="Digital Elevation Model (DEM) 1 meter",
                        bbox=",".join(map(str, transform(inv, p.buffer(10)).bounds)),
                        max=500,
                        outputFormat="JSON",
                    ),
                ).json()
                assert not d["errors"] and d["total"] == len(d["items"])
                save(
                    path,
                    sorted(
                        {
                            v["downloadURL"]
                            for v in d["items"]
                            if "_1M_12_" in v["downloadURL"]
                        }
                    ),
                )
        except Exception as e:
            print(layer, i, type(e).__name__, str(e)[:62], flush=True)


def discover():
    raw = load(W / "inside.gz")
    with ThreadPoolExecutor(5) as pool:
        list(
            pool.map(
                discovery,
                [(i, k, sh.geometry.shape(raw[k])) for i, k in enumerate(order()[:30])],
            )
        )


if __name__ == "__main__":
    run()
    discover()
