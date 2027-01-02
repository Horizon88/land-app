"""One status per held lot and a compact enumeration of every connected set."""

from snowrecon_b71_r28_tiles import *


def graph(k, t):
    events = read(D / "roadsDone")
    pins = {u: x["pin"] for u, x in events.items() if "pin" in x}
    lines = [g for u in pins for g, _ in n.road.features(u, 32654)]
    tree = sh.STRtree(lines)
    with patch.object(land, "T", D24):
        gs = v.local(land.whole(k)[t["index"]])
    ds = sh.distance(gs, tree.geometries[tree.nearest(gs)])
    # Unknown keys remain gaps even for 404s. Positive witnesses suffice for release.
    pending = np.zeros(len(gs), int)
    for u, ix in t["blocks"].items():
        if u not in pins and u not in t["known"]:
            pending[ix] += 1
    held = np.where(ds <= 1000, 0, np.where(pending, 2, 1))
    print(k, "dispositions", Counter(held), flush=True)
    land0 = read(D / ("land" + k))
    ps = pickle.loads((D / ("parts" + k)).read_bytes())
    polygons = [ps[h] for h in land0["ids"]]
    land0["dist"] = sh.distance(polygons, tree.geometries[tree.nearest(polygons)]).tolist()
    land0["road"] = pins
    with (D / ("input" + k)).open("w") as f:
        print(len(polygons), file=f)
        for p, d, e in zip(polygons, land0["dist"], land0["edges"]):
            print(p.area, *p.bounds, int(d <= 1000), len(e), *e, file=f)
    land0.update(
        held=held.tolist(),
        upper=ds.tolist(),
        unseen=pending.tolist(),
        bounds=[[p.area, *p.bounds] for p in polygons],
    )
    write(D / ("graph" + k), land0)
    with (D / ("input" + k)).open() as f:
        counts = subprocess.check_output([D / "graph"], stdin=f).decode()
    print(k, counts, flush=True)
    write(D / ("counts" + k), [list(map(int, row.split())) for row in counts.splitlines()])


if __name__ == "__main__":
    init()
    for k, t in reversed(packed(SCOPE)["towns"].items()):
        if (D / ("land" + k)).exists() and not (D / ("counts" + k)).exists():
            graph(k, t)
