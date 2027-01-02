from inventory120 import *
from identity120 import attrs, match
from itertools import combinations
from dem120 import local, fill
from corners117 import affiliation72
from functools import lru_cache


@lru_cache(None)
def ski():
    return sh.STRtree([sh.from_wkb(v) for v in grid.load(grid.W / "ski.gz")])


def screen(g):
    t = ski()
    gap = g.distance(t.geometries[t.nearest(g)])
    return dict(gap_m=gap, trigger=gap <= 25000, overlap=gap == 0, status="unresolved")


def neighbourhood(c, i, p, out):
    lots = query(c, p.buffer(70))
    g = lots[i, "Private"]
    if not p.envelope.buffer(65).covers(g):
        lots = query(c, g.buffer(70))
    records = attrs(c, g.buffer(150))
    t, cov = match(c, g, records)
    out.update(
        coverage=cov,
        identity="available" if t else "unknown",
        entity_trigger=(
            bool(affiliation72.terms(t[0]) or t[0] in s.us72.operating()) if t else None
        ),
        ring=[],
    )
    group = {i: g}
    for (j, kind), h in sorted(lots.items(), key=lambda a: a[0][0]):
        if j == i or g.distance(h) > 5:
            continue
        e = g.boundary.intersection(h.boundary).length
        row = dict(
            lot=j, gap_m=g.distance(h), edge_m=e, overlap_m2=g.intersection(h).area
        )
        out["ring"].append(row)
        if kind != "Private":
            reason = "other class"
        elif j.startswith("unkeyed"):
            reason = "missing ID"
        else:
            val, row["coverage"] = match(c, h, records)
            reason = (
                "unknown"
                if not t or not val
                else (
                    "different"
                    if all(a != b for a, b in zip(t, val))
                    else "partial" if t != val else "same"
                )
            )
            if reason == "same" and e > 0:
                group[j] = h
        row["relation"] = reason
    out["flags"] = flags(c, group)
    out["same_block"] = sorted(group)
    return group


def layouts(c, i, group, out):
    kept = {}
    out["cuts"] = {}
    for j, g in group.items():
        try:
            h, checks = clip(g)
            out["cuts"][j] = dict(checks=checks, remaining_m2=h.area)
            kept[j] = h
        except Exception as ex:
            out["cuts"][j] = dict(error=type(ex).__name__)
    for size in range(min(len(group), 3)):
        for more in combinations(sorted(set(group) - {i}), size):
            ids = [i, *more]
            r = dict(lots=ids)
            out["layouts"].append(r)
            if not set(ids) <= kept.keys():
                r["status"] = "unresolved boundary coverage"
                continue
            p = sh.union_all([kept[j] for j in ids])
            if p.is_empty or any(
                not kept[i].boundary.intersection(kept[j].boundary).length for j in more
            ):
                r["status"] = "no retained area or edge"
                continue
            g = transform(grid.inv, p)
            fit = n.nw.snow(g)
            r.update(
                key=out["block"] + "-" + str(len(out["layouts"])),
                area_m2=p.area,
                fit=fit,
                fit_status=grade(fit),
                rule10=screen(p),
                origin=list(g.centroid.coords[0]),
            )
            try:
                est = proxy(p)
                if "r_p90_m" not in est:
                    with local():
                        est = fill(p)
                r.update(est, status="estimate")
            except Exception as ex:
                r.update(status="pending proxy " + type(ex).__name__)
            yield r, p


def score(r):
    floor = r["fit"].get("floor_m")
    return (
        r["fit_status"] != "qualified",
        floor is None or r.get("high_m", 0) < floor,
        -r.get("r_p90_m", 0),
        -r["area_m2"],
    )


def run(pilot=False):
    inventory = m.load("inventory")
    groups = m.load("groups") if (m.D / "groups.json").exists() else []
    shapes = grid.load(m.W / "polygons.gz") if (m.W / "polygons.gz").exists() else {}
    for c in COUNTIES[1:]:
        bank = load(c)
        seeds = sorted(
            [
                a
                for a in inventory
                if a["county"] == c
                and a["status"] == "estimate"
                and a["fit_status"] == "qualified"
            ],
            key=score,
        )
        # Include the greatest proxy even if the original high point misses its floor.
        queue = (
            seeds[:1]
            if pilot
            else seeds[:4] + sorted(seeds, key=lambda a: -a["r_p90_m"])[:2]
        )
        for seed in queue:
            i = seed["lot"]
            if any(x["county"] == c and x["anchor"] == i for x in groups):
                continue
            out = dict(
                county=c,
                anchor=i,
                block="U%02d" % (len(groups) + 1),
                layouts=[],
                origin=seed["origin"],
            )
            groups.append(out)
            try:
                group = neighbourhood(c, i, bank[i], out)
                for r, p in layouts(c, i, group, out):
                    shapes[r["key"]] = p.wkb_hex
            except Exception as ex:
                import traceback

                out["error"] = type(ex).__name__
                print(
                    [
                        (f.name, f.lineno)
                        for f in traceback.extract_tb(ex.__traceback__)
                    ],
                    flush=True,
                )
            print(
                c,
                i,
                out.get("identity"),
                out.get("same_block"),
                [(a["status"], a.get("r_p90_m")) for a in out["layouts"]],
                flush=True,
            )
            grid.dump(m.W / "polygons.gz", shapes)
            m.save("groups", groups)


if __name__ == "__main__":
    import sys

    with live():
        run("pilot" in sys.argv)
