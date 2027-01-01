from index92 import *


def collect(job):
    c, ids = job
    file = W / (c + str(ids[0]) + ".poly.gz")
    if file.exists():
        return
    state = c in ["Private", "SITLA"]
    kw = dict(
        objectIds=",".join(map(str, ids)),
        outFields="agency" if state else "PARCEL_ID",
        returnGeometry="true",
        geometryPrecision=4,
        outSR=32612,
    )
    try:
        data = call("state", **kw) if state else edges.query(c, **kw)
        assert len(data["features"]) == len(ids)
        rows = []
        for f in data["features"]:
            if not f.get("geometry"):
                continue
            k = c if state else f["attributes"].get("PARCEL_ID")
            if not k:
                continue
            g = sh.make_valid(geometry(f["geometry"]))
            if g.area:
                rows.append([str(k), g.wkb_hex])
        write(file, rows)
        print(c, ids[0], len(rows), flush=True)
    except Exception as e:
        print("error", c, ids[0], status(e), flush=True)


def batches(c):
    ids = read(W / (c + ".ids"))
    size = 90 if c in ["Private", "SITLA"] else 1900
    for i in range(0, len(ids), size):
        yield c, ids[i : i + size]


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        6
    ) as pool:
        list(
            pool.map(
                collect,
                [job for c in ["Private", "SITLA"] + counties for job in batches(c)],
            )
        )
