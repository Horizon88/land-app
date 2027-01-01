"""Screen each positive shared edge on the retained footprint, including extensions of 29."""

from snowrecon_ravalli112 import (
    D,
    W,
    stage,
    clean,
    prior,
    access,
    ids,
    read,
    save,
    sh,
    shapes,
    patch,
    b,
    Q,
    edge,
    transform,
    sys,
    xy,
)
import snowrecon_mtqueue111 as queue
import snowrecon_mtnative111 as native
import snowrecon_mtgrid111 as grid
import snowrecon_mtmeasure111 as m
import snowrecon_mtblock111 as block

chain_ids = [83, 84, 85, 87, 88, 89, 90]
pair = [k for k, x in read(prior / "site.json")["sections"].items() if x["return_m"]]


def contacts():
    rings = {**read(prior / "neighbours.json"), **read(prior / "outer.json")}
    table = [dict(subject=k, parcel=j, **v) for k in ids for j, v in rings[k].items()]
    stage("edges")
    records = {
        i: access.lookup(i)
        for i in sorted(set(ids) | {v["parcel"] for v in table if v["shared_m"] > 0})
    }
    key = records[ids[0]][0]
    assert all(key) and all(records[k][0] == key for k in ids)
    for v in table:
        v["connected"] = v["shared_m"] > 0
        rec = records.get(v["parcel"])
        if v["connected"]:
            v["status"] = (
                "unknown"
                if not rec or not all(rec[0])
                else "same_block" if rec[0] == key else "other_owner"
            )
            if v["status"] == "same_block":
                v["block"] = "Q6"
    save(D / "edges.json", table)
    lots = {i: x[1] for i, x in records.items() if x and x[0] == key}
    print(len(lots), set(lots) - set(shapes("extra")))
    save(D / "flags.json", {i: dict(records[i][2], block="Q6") for i in lots})
    sub = D / "basin"
    sub.mkdir(exist_ok=True)
    save(sub / "upper-polygons.json", lots)
    clean("edges")
    with patch.multiple(queue, D=D, stage=stage, clean=clean):
        queue.layers("basin")


def prepare():
    with patch.object(queue, "D", D):
        polys = shapes("basin")
    core = Q[51]["lots"]
    options = {
        51: core,
        100: pair,
        **{int(i): v["lots"] for i, v in read(prior / "extra/fits.json").items()},
    }
    for j, k in enumerate(sorted(set(polys) - set(pair)), 201):
        lots = pair + [k]
        if sh.union_all([polys[i] for i in lots]).geom_type != "Polygon":
            lots.append(core[0])
        options[j] = sorted(lots)
    fits = {}
    for k, lots in options.items():
        p = sh.union_all([polys[i] for i in lots])
        fit = b.prev.fit(p)
        status = "eligible" if fit["status"] == "qualified" else fit["status"]
        if p.geom_type != "Polygon":
            status = "disconnected"
        print(k, status, lots, fit["floor_m"])
        fits[k] = dict(lots=lots, fit=fit, status=status, block="Q6")
    save(D / "basin/fits.json", fits)
    area = transform(edge.ll, sh.union_all(list(polys.values())))
    folder = stage("basin")
    products = [
        w["url"] for w in read(prior / "extra/native.json")[0]["info"]["windows"]
    ]
    print(transform(xy, area).bounds)
    save(
        folder / "jobs",
        dict(grid0=dict(native.f.n.row("grid0", area), preferred=products)),
    )
    save(folder / "grid0.json", products)
    with patch.object(native.requests, "head", native.native.size), patch.object(
        native.f.n.audit, "fetch_range", native.native.chunk
    ), patch.object(native.f.n.audit, "metadata", lambda job: None):
        if not (folder / "grid0.identity").exists():
            b.window("grid0")
    info = read(folder / "grid0.info")
    tests = read(folder / "grid0.identity")
    print(info["bounds"], info["missing"])
    assert not info["missing"] and all(
        v["valid"] and v["different"] == 0 and v["resolution_m"] == 1 for v in tests
    )
    save(D / "basin/native.json", [dict(info=info, tests=tests)])


def measure(label="basin"):
    with patch.object(queue, "D", D), patch.multiple(m, D=D, W=W, stage=stage):
        m.measure(label)


def chain():
    folder = D / "chain"
    folder.mkdir(exist_ok=True)
    fits = read(prior / "chain/fits.json")
    assert all(fits[str(k)]["status"] == "eligible" for k in chain_ids)
    save(folder / "fits.json", {k: fits[str(k)] for k in chain_ids})
    save(folder / "retained.json", read(prior / "chain/retained.json"))
    with patch.multiple(grid, D=D, stage=stage):
        grid.run()
    assert (
        read(folder / "native.json")[0]["info"]["sha256"]
        == read(prior / "chain/native.json")[0]["info"]["sha256"]
    )
    measure("chain")
    clean("chain")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
