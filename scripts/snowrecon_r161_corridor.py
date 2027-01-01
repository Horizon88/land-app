"""Reconcile the original holds, growth ledger and supplemental missing roads."""

from snowrecon_r161_growth import *
from snowrecon_r160_proof import box, roadkeys
from snowrecon_r160_native import acquire, keys, geo, sha
from snowrecon_r160_delta import test
from snowrecon_r160_screen import straight
import math


def census():
    d, s, c, gs, codes = setup()
    growth = read(T / "trials161")
    cases = {}
    large = {}

    def add(k, ids, prior, reason):
        if len(ids) > 5:
            large[k] = dict(count=len(ids), reason=reason)
            return
        ids = tuple(sorted(ids))
        x = cases.setdefault(ids, dict(members=ids, origins={}, prior=prior))
        x["origins"][k] = reason

    for i, x in enumerate(growth["rows"]):
        if x["status"] in ("corridor unproven", "native coverage unresolved"):
            add("growth/" + str(i), x["members"], x["prior"], x["status"])
    for k, v in d["results"].items():
        if v["status"] in ("native coverage unresolved", "snow hold"):
            add(k, [c["ids"][j] for j in c["members"][k]], k, v["status"])
    for k, v in s["outcomes"].items():
        if (
            v["status"]
            in ("native coverage unresolved", "snow hold", "corridor unproven")
            or "missing" in v
        ):
            add(k, v["members"], k, v["status"])
    banned = excluded()
    assert all(
        codes[i].startswith("01") and i not in banned for group in cases for i in group
    )
    shapes = {}
    todo = set()
    used = set()
    missing = {}
    for ids, x in cases.items():
        z = sh.union_all([gs[k] for k in ids])
        x.update(km=min(m.belt.distances(z).values()), town=codes[ids[0]])
        x["band"] = int(x["km"] // 10) * 10
        h = shapes[ids] = local(z)
        b = h.buffer(-10)
        x["area"] = h.area
        for k in roadkeys(h):
            if k in files:
                used.add(k)
            elif b.distance(box(k)) <= 1000:
                missing.setdefault(ids, set()).add(k)
    print(
        "sets",
        len(cases),
        len(large),
        len(missing),
        len(set().union(*missing.values())),
        flush=True,
    )
    for ids in sorted(
        missing,
        key=lambda j: (
            not any(k.startswith("growth/") for k in cases[j]["origins"]),
            cases[j]["band"],
            len(missing[j]),
            len(j),
            j,
        ),
    ):
        if len(todo | missing[ids]) <= 200:
            todo.update(missing[ids])
    write(T / "road161", sorted(todo))
    assert len(todo) <= 200
    acquire(sorted(todo)[:100])
    acquire(sorted(todo)[100:])
    used.update(todo)
    tree, refs = network(used, files)
    for ids, x in cases.items():
        b = shapes[ids].buffer(-10)
        x["missing"] = sorted(missing.get(ids, set()) - todo)
        j = tree.nearest(b)
        x.update(road=b.distance(tree.geometries[j]), tile=refs[j][0])
        x["new"] = bool(missing.get(ids)) and not x["missing"]
        if x["missing"]:
            x["status"] = "corridor unproven"
        elif x["road"] > 1000:
            x.update(status="outside corridor", margin=x["road"] - 1000)
        else:
            x["status"] = "inside"
    print(
        collections.Counter((x["status"], x["new"]) for x in cases.values()), flush=True
    )
    write(
        T / "cases161",
        dict(
            cases=list(cases.values()),
            blocks=large,
            newRoad=sorted(todo),
            pins={k: sha(files[k].read_bytes()) for k in sorted(used)},
        ),
    )
    save("network161", (tree, refs))
    save("shapes161", shapes)


if __name__ == "__main__":
    census()


def freeze():
    d, s, c, gs, codes = setup()
    data = read(T / "cases161")
    tree, refs = load("network161")
    shapes = load("shapes161")
    by = collections.defaultdict(dict)
    original = set()
    for k, x in d["trials"].items():
        original.update(c["ids"][j] for j in c["members"][k])
    for row in data["cases"]:
        label = row["town"] + "/" + str(row["band"])
        if row["status"] != "inside":
            continue
        for k in row["members"]:
            label = (
                codes[k]
                + "/"
                + str(10 * int(min(m.belt.distances(gs[k]).values()) // 10))
            )
            if k in by[label]:
                continue
            z = local(gs[k])
            seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
            by[label][k] = (
                z.intersection(sh.union_all(sh.buffer(seg, 1000, quad_segs=128)))
                if len(seg)
                else sh.Polygon()
            )
    atlas = {}
    for code, areas in by.items():
        new = {
            i
            for x in data["cases"]
            if x["new"] and x["status"] == "inside"
            for i in x["members"]
        } - original
        atlas[code] = dict(
            lots=len(areas),
            m2=sh.union_all(list(areas.values())).area,
            newM2=sh.union_all([v for k, v in areas.items() if k in new]).area,
        )
    data["atlas"] = atlas
    data["controls"] = read(T / "controls161")
    write("docs/snowrecon_r161_census.json", data)
    print(atlas)
