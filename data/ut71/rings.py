from records import *
from compare import trees, clipped, boundary
from layers import search, fetch
from snowrecon_owner_blocks import groups


def gather(c):
    path = W / (c + ".full")
    if path.exists():
        return
    keys = sorted(ids()[c])
    d = query(
        c,
        where=ut.clause(keys),
        outFields="PARCEL_ID,OWN_TYPE",
        outSR=32612,
        geometryPrecision=4,
    )
    parts = defaultdict(list)
    for f in d["features"]:
        a = f["attributes"]
        if a["OWN_TYPE"] == "Private":
            parts[a["PARCEL_ID"]].append(sh.make_valid(geometry(f["geometry"])))
    save(path, {k: sh.geometry.mapping(sh.union_all(v)) for k, v in parts.items()})


def full():
    return {
        p.stem + "|" + k: sh.geometry.shape(g)
        for p in W.glob("*.full")
        for k, g in read(p).items()
    }


def extra():
    g = full()
    m = mask()
    tasks = []
    for i, k in targets():
        c = k.split("|")[0]
        near = [
            p
            for j, p in g.items()
            if j.split("|")[0] == c and m.covers(p) and p.intersects(g[k])
        ]
        bounds = sh.box(*sh.total_bounds(near)).buffer(60).bounds
        for s in ("state", "sma"):
            tasks.append((s, 1000 + i, 0, bounds))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(search, tasks))
    tasks = []
    for s in ("state", "sma"):
        old = {i for p in W.glob(s + "-*.wkb.gz") for i in load(p)["ids"]}
        new = sorted({i for p in W.glob(s + "-*.list") for i in read(p)} - old)
        for j in range(0, len(new), 20):
            tasks.append((s, new[j : j + 20]))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, tasks))


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(gather, ids()))
    extra()
