from edges import *
from collections import defaultdict, Counter
from snowrecon_ak_matsu_land import geometry


def inventory():
    ids = defaultdict(set)
    for p in W.glob("*.ids"):
        ids[p.name.split(".")[0]].update(read(p))
    return ids


def fetch(job):
    c, ids = job
    path = W / (c + "." + str(ids[0]) + ".geo.gz")
    if path.exists() and load(path)["ids"] == ids:
        return
    try:
        d = query(
            c,
            objectIds=",".join(map(str, ids)),
            outFields="PARCEL_ID,OWN_TYPE",
            outSR=32612,
            returnGeometry="true",
            geometryPrecision=4,
        )
        assert len(d["features"]) == len(ids)
        rows = []
        for a in d["features"]:
            props = a["attributes"]
            assert props["OWN_TYPE"] == "Private"
            if not a.get("geometry"):
                raise ValueError("null geometry")
            g = sh.make_valid(geometry(a["geometry"]))
            rows.append([props["PARCEL_ID"], sh.geometry.mapping(g)])
        dump(path, dict(ids=ids, rows=rows))
        print(c, len(rows), flush=True)
    except Exception as e:
        print(c, ids[0], type(e).__name__, str(e)[:80], flush=True)


def batches71():
    for c, ids in sorted(inventory().items()):
        for i in range(0, len(ids), 350):
            yield c, sorted(ids)[i : i + 350]


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, batches71()))
