"""Screen all projected lots against the passing snow mesh and witnessed public corridor."""

from snowrecon_b71_r24_snow import *
from snowrecon_b71_r12_permit import measure_lots
import snowrecon_b71_r10_land as land
from snowrecon_b71_r23_graph import connected


@lru_cache(1)
def evidence():
    out = defaultdict(set)
    for name in ["b71_r10_ledger", "b71_r12_ledger"]:
        for k, x in doc(name)["members"].items():
            if not k.startswith("01"):
                out[k].update(x.values())
    for h, x in json.load(gzip.open(P23 + "_census.json.gz"))["lots"].items():
        if not x["stop"] and not x["hold"]:
            out[x["k"]].add(h)
    return out


def screen(k):
    f = D24 / ("land" + k)
    if f.exists():
        return
    disk()
    z = read(D24 / ("snow" + k))
    with patch.object(land, "T", D24):
        gs = land.whole(k)
    flags = Counter()
    rows = {}
    result = dict(whole=len(gs), flags=flags, ids=[], edges=[], dist=[], clips={}, road=z["road"])
    lines = [g for key in z["road"] for g, _ in n.road.features(key, 32654)]
    if z["passing"] and len(gs):
        mask = sh.union_all([climate.mesh_cell(u) for u, row in z["cells"].items() if row[-1] == "pass"])
        sh.prepare(mask)
        ix = np.flatnonzero(sh.intersects(mask, gs) & ~sh.touches(gs, mask))
        flags["no passing cell"] = len(gs) - len(ix)
        gs = gs[ix]
        if not lines:
            flags["no cached public corridor"] = len(gs)
        elif len(gs):
            tree = sh.STRtree(lines)
            pg = v.local(gs)
            ds = sh.distance(pg, tree.geometries[tree.nearest(pg)])
            result["rawTouch"] = int((ds <= 1000).sum())
            if k[:2] != "06":
                known = set(evidence()[k])
                if Path("docs/snowrecon_b71_r12_" + k + ".json.gz").exists():
                    known.update(ledger15(k)["members"].values())
                selected = np.array([h in known for h in ids(gs)])
                flags["unknown Chubu building or piste evidence"] = int((~selected).sum())
                gs = gs[selected]
            if len(gs):
                active = np.arange(len(gs))
                with patch.object(land, "T", D23):
                    for key, index in [("operating", land.resorts())] + (
                        list(land.osm(k, gs)) if k[:2] == "06" else []
                    ):
                        stop = land.remove(gs, active, index, key)
                        flags[key] = len(stop)
                        active = np.setdiff1d(active, stop)
                if len(active):
                    gs = gs[active]
                    for h, (record, p) in zip(ids(gs), measure_lots(k, gs)):
                        if record["clips"]:
                            result["clips"][h] = record
                        if not p.area:
                            flags["no permitted remainder"] += 1
                        elif h in rows:
                            flags["duplicate"] += 1
                        else:
                            rows[h] = p
    else:
        flags["no passing cell"] = len(gs)
    hs = sorted(rows)
    ps = [rows[h] for h in hs]
    edges = [[] for _ in ps]
    if ps:
        tr = sh.STRtree(ps)
        for i, p in enumerate(ps):
            for j in map(int, tr.query(p, predicate="intersects")):
                if i >= j:
                    continue
                cut = sh.intersection(p, ps[j], grid_size=1e-6)
                if cut.length and cut.buffer(-2.5).is_empty:
                    edges[i].append(j)
                    edges[j].append(i)
        result.update(
            ids=hs,
            edges=list(map(sorted, edges)),
            dist=sh.distance(ps, tree.geometries[tree.nearest(ps)]).tolist(),
        )
    assert sum(flags.values()) + len(rows) == result["whole"]
    (D24 / ("parts" + k)).write_bytes(pickle.dumps(rows))
    write(f, result)
    print(
        k,
        flags,
        len(rows),
        result.get("rawTouch"),
        sum(x <= 1000 for x in result["dist"]),
        max(map(len, edges), default=0),
        flush=True,
    )


if __name__ == "__main__":
    setup24()
    import sys

    for k in sys.argv[1:] or sorted(read(D24 / "before")["archives"]):
        if (D24 / ("whole" + k)).exists():
            screen(k)
