from run120 import m, metered, requests, patch
from native117 import (
    cached,
    query,
    flags,
    token,
    clip,
    edges,
    grid,
    sh,
    get117,
    n,
    b,
    transform,
    travel,
    access,
    Path,
)
from desk118 import grade
from contextlib import contextmanager


def fetch(url, method="GET", **kw):
    return requests.request(method, url, **kw)


@contextmanager
def live():
    with metered(), patch.object(edges, "get", fetch), patch.object(b, "fetch", fetch):
        yield


def weber():
    old = {v["key"]: v for v in m_old()}
    anchors = cached("Weber")
    rings = {}
    rows = []
    for block, i, j in [
        ("B04", "160040001", "160010004"),
        ("B05", "170910035", "170910027"),
    ]:
        lots = query("Weber", anchors[i].buffer(150))
        g = lots[i, "Private"]
        lots = query("Weber", g.buffer(150))
        h = lots[j, "Private"]
        lots = query("Weber", g.union(h).buffer(150))
        g, h = lots[i, "Private"], lots[j, "Private"]
        print(
            block,
            len(lots),
            g.area,
            h.area,
            g.boundary.intersection(h.boundary).length,
            flush=True,
        )
        group = {i: g, j: h}
        rings[block] = dict(
            ids=[i, j],
            edge_m=g.boundary.intersection(h.boundary).length,
            contacts={},
            cuts={},
        )
        r = rings[block]
        key = token("Weber", i, g)
        memo = {i: key}
        for x, p in group.items():
            r["contacts"][x] = []
            for (k, kind), q in sorted(lots.items(), key=lambda a: a[0][0]):
                if k == x or p.distance(q) > 5:
                    continue
                edge = p.boundary.intersection(q.boundary).length
                why = "other class"
                if kind == "Private":
                    if k not in memo:
                        memo[k] = token("Weber", k, q)
                    why = (
                        "unknown"
                        if not key or not memo[k]
                        else (
                            "same"
                            if memo[k] == key
                            else (
                                "different"
                                if not any(a == z for a, z in zip(key, memo[k]))
                                else "partial"
                            )
                        )
                    )
                r["contacts"][x].append(
                    dict(
                        lot=k,
                        edge_m=edge,
                        gap_m=p.distance(q),
                        relation=why,
                        overlap_m2=p.intersection(q).area,
                    )
                )
            m.save("rings", rings)
        print(
            block,
            [
                (x, [(a["lot"], a["relation"]) for a in contacts])
                for x, contacts in r["contacts"].items()
            ],
            flush=True,
        )
        kept = {}
        for x, p in group.items():
            kept[x], checks = clip(p)
            r["cuts"][x] = dict(checks=checks, remaining_m2=kept[x].area)
        r["retained_edge_m"] = kept[i].boundary.intersection(kept[j].boundary).length
        m.save("rings", rings)
        for suf, ids in [("1", [i]), ("2", [i, j])]:
            k = block + "-" + suf
            p = sh.union_all([kept[x] for x in ids])
            fit = n.nw.snow(transform(grid.inv, p))
            v = old[k]
            print(k, p.area - v["area_m2"], fit == v["fit"], flush=True)
            rows.append(
                dict(
                    key=k,
                    lots=ids,
                    area_m2=p.area,
                    fit=fit,
                    available_fit=fit,
                    fit_status=grade(fit),
                    scope="SGID",
                    flags=v["flags"],
                    travel=v["travel"],
                    geometry=sh.geometry.mapping(p),
                )
            )
        m.save("weber", rows)


def m_old():
    import json

    return json.load(open("data/ut118/desk.json"))


if __name__ == "__main__":
    with live():
        weber()
