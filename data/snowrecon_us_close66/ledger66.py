from layers66 import *
from snowrecon_rank_mt55 import width, permitted
from snowrecon_fs_edge_mt import edge
import snowrecon_fs_edge_ornvut as west
from functools import lru_cache
import itertools


@lru_cache(None)
def trees(mt):
    if mt:
        u.mt.ce.mt.W = WORK
        u.mt.ce.mt.configure()
        return edge.layers("mt")
    west.W = WORK
    return west.layers("ut")


def layer(p, g):
    cut = p.intersection(g)
    stats = n.ob.overlap(p, cut)
    return dict(
        area_m2=cut.area,
        depth_m=stats["max_depth_m"] if stats else 0,
        width_m=width(cut) if cut.area else 0,
    )


def screen(row, mapped):
    if (
        row.get("yellowstone", "").startswith("match")
        or row["operator"] == "resort_operator"
    ):
        return "not a lead: resort or club land"
    if (
        mapped["inside"]
        or mapped["within_5m"]
        or row["operator"] == "club_or_hoa"
        or any(row.get(k, "").startswith("match") for k in ["irs", "weber"])
    ):
        return "review"
    return "unresolved"


def ledger(r):
    raw = geo(r)
    roots_here = roots(r)
    rows = read(WORK / f"{r}.blocks")
    maps = read(D / "maps.json")["results"][str(r)]
    reference = read(D / "reference.json")["lots"]
    flags = read(D / "flags.json")[str(r)]
    for i, v in rows.items():
        v["rule10"] = screen(v, maps[i])
        if r in MT and (
            reference[i]["inside"] or reference[i]["comparison"].startswith("match")
        ):
            v["rule10"] = "review"
        if flags[i].get("subdivision_flag"):
            v["rule10"] = "review"
    if r not in ORDER:
        return dict(roots=roots_here, lots=rows)
    fee, nf, tribe = trees(r in MT)
    full = {i: transform(edge.xy, p) for i, p in raw.items()}
    extent = sh.union_all(list(full.values())).envelope.buffer(50)
    state = read(WORK / f"{r}.state")
    layers = {
        "PAD-US": edge.clip(fee, extent),
        "DNRC" if r in MT else "BLM SMA": sh.union_all(
            [transform(edge.xy, sh.geometry.shape(v["geometry"])) for v in state]
        ),
    }
    forest = sh.union_all(
        [edge.clip(nf, extent)]
        + [
            transform(edge.xy, sh.geometry.shape(v["geometry"]))
            for v in state
            if v["forest"]
        ]
    )
    public = sh.union_all(list(layers.values()))
    clipped = {}
    for i, p in full.items():
        row = rows[i]
        links = row["contacts"] = {
            j: u.prev.contact(p, full[j])
            for j in roots_here
            if i != j and p.intersects(full[j])
        }
        row["forest_contact_5m_m"] = edge.public_contact(p, forest, 5)
        row["layers"] = {k: layer(p, g) for k, g in layers.items()}
        if not row["block"] or row["block"] not in {
            rows[k]["block"] for k in roots_here
        }:
            reason = "different or unverified block"
        elif (
            row["private"] is False
            or row["kind"] == "government"
            or len(tribe.query(p, predicate="intersects"))
        ):
            reason = "public or tribal"
        elif row["rule10"] != "unresolved":
            reason = row["rule10"]
        elif not permitted(row["layers"]):
            reason = "boundary review"
        else:
            q = edge.polygon(p.difference(public))
            if q.is_empty:
                reason = "no private remainder"
            else:
                reason = "eligible"
                clipped[i] = q
        row["reason"] = reason
    graph = {
        i: {
            j
            for j, q in clipped.items()
            if i != j
            and rows[i]["block"] == rows[j]["block"]
            and u.prev.contact(p, q)["connected"]
        }
        for i, p in clipped.items()
    }
    groups = sorted(
        n.ob.groups(graph, set(roots_here) & graph.keys()), key=lambda t: (len(t), t)
    )
    included = set(itertools.chain.from_iterable(groups))
    for i in clipped.keys() - included:
        rows[i]["reason"] = "no connected path to an eligible root within five lots"
    layouts = {}
    for group in groups:
        q = sh.union_all([clipped[i] for i in group])
        fit = nw.snow(transform(edge.ll, q))
        status = (
            "disconnected"
            if q.geom_type != "Polygon"
            else "no_R0_floor" if fit["floor_m"] is None else "eligible_for_lidar"
        )
        layouts["+".join(group)] = dict(status=status, fit=fit)
    save(
        WORK / f"{r}.private",
        {
            i: sh.geometry.mapping(transform(edge.ll, g))
            for i, g in clipped.items()
            if i in included
        },
    )
    return dict(roots=roots_here, lots=rows, layouts=layouts)


if __name__ == "__main__":
    for r in MT + list(UT):
        result = ledger(r)
        print(
            r,
            len(result.get("layouts", {})),
            [
                (i, v.get("reason"))
                for i, v in result["lots"].items()
                if i in candidates(r)
            ],
            flush=True,
        )
        save(D / f"{r}.json", result)
