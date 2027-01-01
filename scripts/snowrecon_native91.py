"""Full-layout eligibility and native-meter checks, without publishing any claim."""

import sys
from collections import defaultdict

from snowrecon_blocks91 import (
    GROUPS,
    D,
    W,
    edge,
    g,
    gate,
    init,
    r,
    read,
    save,
    sh,
    transform,
    where,
)

# Native range requests run inside a spawned interpreter.
if __name__ == "__mp_main__":
    r.c.a.e.guard = r.guard
    r.c.a.e.WORK = W


def history():
    cites = defaultdict(set)
    measured = set()
    for p in [
        g.ROOT / "data" / ("snowrecon_us_" + s)
        for s in [
            "lidar_claims.json",
            "blocks_ut_nv_id/layouts.json",
            "neighbour_evidence/layouts.json",
        ]
    ] + [
        D.parent / x
        for x in [
            "floor86/compare.json",
            "gaps88/layouts.json",
            "retry90/layouts.json",
            "id76/regional-layouts.json",
        ]
    ]:
        for key, v in read(p).items():
            for i in key.split("+"):
                cites[i].add(str(p.relative_to(g.ROOT)))
            if (
                any(x["status"] == "measured" for x in v.get("fits", {}).values())
                or v.get("terrain", {}).get("return_m") is not None
            ):
                measured.add(frozenset(key.split("+")))
    return cites, measured


def plan():
    cites, measured = history()
    rows = {}
    eligible = []
    for region in GROUPS:
        if region == "Salmon":
            continue
        dest = where(region)
        data = read(dest / "contacts.json")
        corr = read(dest / "corridors.json")
        for k, x in read(dest / "layouts.json").items():
            d = data[x["county"]]
            ids = x["ids"]
            x.update(
                region=region, previous={i: sorted(cites[i]) for i in ids if cites[i]}
            )
            rows[k] = x
            x["land"] = (
                gate.EXCLUDED
                if any(d["screen"][i]["land"] == gate.EXCLUDED for i in ids)
                else "unresolved"
            )
            if x["land"] == gate.EXCLUDED:
                x["status"] = gate.EXCLUDED
            if x["status"] != "qualified":
                continue
            if frozenset(ids) in measured:
                x["status"] = "previous measurement"
                continue
            best = min(int(i) for i, m in x["outside_m"].items() if m == 0)
            x["complete_rank"] = best
            x["status"] = "deferred"
            eligible.append((len(ids) > 3, -corr[best - 1]["drop_m"], -len(ids), k))
    shapes = {}
    grids = defaultdict(list)
    for *_, k in sorted(eligible)[:15]:
        x = rows[k]
        cuts = read(W / (x["county"] + ".cuts"))
        geom = transform(
            edge.ll, sh.union_all([sh.from_wkb(cuts[i]["geom"]) for i in x["ids"]])
        )
        shapes[k] = sh.geometry.mapping(geom)
        grid = next(
            (j for j, v in grids.items() if any(geom.intersection(a).area for a in v)),
            f"native91-{len(grids):02}",
        )
        x.update(grid=grid, status="pending_lidar")
        grids[grid].append(geom)
        print(k, grid, flush=True)
    save(W / "plans", rows)
    save(W / "footprints", shapes)
    save(W / "jobs", {j: r.b.n.row(j, sh.union_all(v)) for j, v in grids.items()})


if __name__ == "__main__":
    init()
    if "plan" in sys.argv:
        plan()
    if "native" in sys.argv:
        r.c.west.metadata()
        r.c.native()
    if "measure" in sys.argv:
        g.measure()
