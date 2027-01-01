"""Q6 alternative. Search connected subsets first, never assign the regional bound to a lot."""

import sys, itertools
import snowrecon_ravalli112 as old
import snowrecon_ravalli_blocks112 as block
import snowrecon_mtqueue111 as queue
import snowrecon_mtmeasure111 as m
from snowrecon_ravalli112 import (
    read,
    save,
    prior,
    base,
    r,
    patch,
    sh,
    edge,
    transform,
    b,
    xy,
    inv,
)
import snowrecon_search_gate2 as gate

R = old.D
D = R / "alternative"
W = old.W.parent / "ravalli113"
polys = {k: sh.geometry.shape(v) for k, v in read(R / "basin/retained.json").items()}
keys = sorted(polys)
labels = {k: f"Q{i:02}" for i, k in enumerate(keys, 1)}
line = transform(
    edge.xy,
    sh.LineString(read(prior / "route-103.json")["paths"]["descent"]["polyline"]),
)
required = [k for k in keys if polys[k].intersection(line).length > 0]


def stage(name):
    with patch.multiple(old, D=D, W=W):
        return old.stage(name)


def clean(name):
    with patch.multiple(old, D=D, W=W):
        return old.clean(name)


def connected(lots, adj):
    seen = {lots[0]}
    while True:
        nxt = seen | {k for k in lots if any(adj[i].get(k, 0) > 0 for i in seen)}
        if nxt == seen:
            return len(seen) == len(lots)
        seen = nxt


def choices():
    D.mkdir(exist_ok=True)
    adj = {
        k: {
            j: polys[k].boundary.intersection(polys[j].boundary).length
            for j in keys
            if j != k
        }
        for k in keys
    }
    rows = []
    for size in range(len(required), 6):
        for rest in itertools.combinations(
            sorted(set(keys) - set(required)), size - len(required)
        ):
            lots = required + list(rest)
            if not connected(lots, adj):
                continue
            p = sh.union_all([polys[k] for k in lots])
            assert p.covers(line) and all(
                read(R / "flags.json")[k]["block"] == "Q6" for k in lots
            )
            fit = b.prev.fit(p)
            rows.append(
                dict(
                    lots=[labels[k] for k in lots],
                    fit=fit,
                    above=fit["status"] == "qualified"
                    and fit["floor_m"]
                    <= read(prior / "stop-103.json")["longest"]["start_m"],
                )
            )
    print(
        len(rows),
        sum(x["above"] for x in rows),
        [
            (i, x["lots"], x["fit"]["floor_m"])
            for i, x in enumerate(rows)
            if len(x["lots"]) <= 3
        ],
    )
    save(D / "choices.json", rows)
    save(
        D / "edges.json",
        {
            labels[i]: {labels[j]: v for j, v in g.items() if v > 0}
            for i, g in adj.items()
        },
    )


def grid():
    sub = D / "basin"
    sub.mkdir(exist_ok=True)
    save(sub / "retained.json", read(R / "basin/retained.json"))
    with patch.multiple(block, D=D, W=W, stage=stage), patch.object(queue, "D", D):
        block.prepare()
    assert (
        read(sub / "native.json")[0]["info"]["sha256"]
        == read(R / "basin/native.json")[0]["info"]["sha256"]
    )
    (sub / "fits.json").unlink()


def measure():
    fits = {
        i: dict(row, block="Q6", status="eligible")
        for i, row in enumerate(read(D / "choices.json"))
        if len(row["lots"]) <= 3 and (row["above"] or i == 0)
    }
    assert all(x["fit"]["status"] == "qualified" for x in fits.values())
    save(D / "basin/fits.json", fits)
    save(
        D / "basin/retained.json",
        {labels[k]: sh.geometry.mapping(p) for k, p in polys.items()},
    )
    with patch.object(queue, "D", D), patch.multiple(m, D=D, W=W, stage=stage):
        m.measure("basin")


def routes():
    import snowrecon_mtroutes111 as check

    with patch.object(queue, "D", D), patch.multiple(m, D=D, W=W), patch.object(
        check, "D", D
    ):
        for i in read(D / "basin/fits.json"):
            check.verify("basin", int(i))


def outside():
    rings = {**read(prior / "outer.json"), **read(prior / "neighbours.json")}
    names = dict(labels)
    for k in keys:
        if labels[k] in ["Q01", "Q03", "Q04", "Q10"]:
            for j in rings[k]:
                names.setdefault(j, "X" + str(len(names) + 1))
    stage("pairs")
    anchor = queue.lookup(keys[2])[0]
    assert all(anchor)
    more = {}
    for j in rings[keys[2]]:
        if j in labels:
            continue
        ident, geo, _ = queue.lookup(j)
        assert ident == anchor
        more[names[j]] = geo
    clean("pairs")
    folder = D / "pairs"
    folder.mkdir(exist_ok=True)
    save(folder / "upper-polygons.json", more)
    with patch.multiple(queue, D=D, stage=stage, clean=clean):
        queue.layers("pairs")
    check = {}
    for name, geom in read(folder / "retained.json").items():
        extra = sh.geometry.shape(geom)
        anchor = polys[keys[2]]
        fit = b.prev.fit(anchor.union(extra))
        check[name] = dict(
            shared_m=anchor.boundary.intersection(extra.boundary).length,
            fit=fit,
            start_margin_m=read(D / "stop-8.json")["longest"]["start_m"]
            - fit["floor_m"],
        )
    print(check)
    save(folder / "checks.json", check)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
