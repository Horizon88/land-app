from bound import *
from collections import defaultdict
from snowrecon_ak_matsu_land import geometry

SERVICES = dict(sma=(SMA, "ADMIN_AGENCY_CODE"), state=(STATE, "agency"))


def call(layer, **kw):
    url, field = SERVICES[layer]
    data = get(url + "/query", params=dict(f="json", **kw)).json()
    if data.get("error"):
        raise ValueError(str(data["error"]["code"]))
    assert not data.get("exceededTransferLimit")
    return data


def group(geo):
    cells = defaultdict(list)
    for k, p in geo.items():
        x, y = p.centroid.coords[0]
        cells[int(x // 10000), int(y // 10000)].append(k)
    return cells


def search(job):
    layer, i, j, b = job
    dst = W / f"{layer}-{i}-{j}.list"
    if dst.exists():
        return
    try:
        data = call(
            layer,
            where="1=1",
            geometry=",".join(map(str, b)),
            inSR=32612,
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
        )
        save(dst, data["objectIds"] or [])
    except Exception as e:
        print(layer, i, j, type(e).__name__, str(e)[:80], flush=True)


def fetch(job):
    layer, ids = job
    dst = W / f"{layer}-{ids[0]}.wkb.gz"
    if dst.exists() and load(dst)["ids"] == ids:
        return
    try:
        data = call(
            layer,
            objectIds=",".join(map(str, ids)),
            outFields=SERVICES[layer][1],
            returnGeometry="true",
            outSR=32612,
            geometryPrecision=4,
        )
        assert len(data["features"]) == len(ids)
        rows = []
        for a in data["features"]:
            g = geometry(a["geometry"])
            rows.append([a["attributes"][SERVICES[layer][1]], g.wkb_hex])
        dump(dst, dict(ids=ids, rows=rows))
        print(layer, ids[0], len(rows), flush=True)
    except Exception as e:
        print(layer, ids[0], type(e).__name__, str(e)[:80], flush=True)


def jobs():
    geo = {
        k: sh.geometry.shape(v) for k, v in load(W / "inside.gz").items() if k in keep()
    }
    for (i, j), keys in group(geo).items():
        b = sh.box(*sh.total_bounds([geo[k] for k in keys])).buffer(50).bounds
        for layer in SERVICES:
            yield layer, i, j, b


@lru_cache(None)
def keep():
    return set(load(W / "remain.gz"))


def batches71():
    for layer in SERVICES:
        ids = sorted({k for p in W.glob(layer + "-*.list") for k in read(p)})
        print(layer, len(ids), flush=True)
        step = 10 if layer == "sma" else 50
        for a in range(0, len(ids), step):
            yield layer, ids[a : a + step]


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        tasks = list(jobs())
        print(len(tasks), flush=True)
        list(pool.map(search, tasks))
        list(pool.map(fetch, batches71()))
