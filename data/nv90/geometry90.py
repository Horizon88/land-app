from union90 import *


def fetch(job):
    layer, ids = job
    f = W / (layer + "-" + hashlib.sha256(str(ids).encode()).hexdigest()[:16] + ".gz")
    if f.exists():
        return read(f)
    kw = dict(
        objectIds=",".join(map(str, ids)),
        returnGeometry="true",
        outSR=32611,
        outFields="OBJECTID,"
        + ("APN,County" if layer == "parcels" else "ADMIN_AGENCY_CODE"),
    )
    try:
        d = (
            edges.get(SERVICE + "/query", params=dict(f="json", **kw)).json()
            if layer == "parcels"
            else call("sma", **kw)
        )
        assert not d.get("exceededTransferLimit")
        found = {}
        for v in d["features"]:
            a = v["attributes"]
            g = sh.make_valid(geometry(v["geometry"]))
            if not g.area:
                continue
            found[str(a["OBJECTID"])] = [
                a.get("ADMIN_AGENCY_CODE") if layer == "sma" else a.get("County"),
                str(a.get("APN") or ""),
                g.wkb_hex,
            ]
        assert set(map(int, found)) == set(ids)
        write(f, found)
        print(layer, ids[0], len(ids), flush=True)
        return found
    except Exception as e:
        print("error", layer, ids[0], status(e), flush=True)
        return {}


def jobs():
    data = [read(f) for f in W.glob("index-*")]
    for layer, size in [("sma", 1), ("parcels", 120)]:
        ids = sorted({i for a in data for i in a.get(layer, [])})
        for j in range(0, len(ids), size):
            yield layer, ids[j : j + size]


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        3
    ) as pool:
        for _ in pool.map(fetch, jobs()):
            pass
