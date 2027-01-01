"""Apply #668 independently to each original lot before rebuilding any adjacency."""

from snowrecon_b71_r12_readmit import *
import snowrecon_field102 as field
import time


def project(g):
    return v.local(g)


def measure_lots(k, g):
    masks = [{} for _ in g]
    for source, tree in layers(k[:2], sh.box(*sh.total_bounds(g)).buffer(0.001)):
        assert tree is not None
        a, b = tree.query(g, predicate="intersects")
        local = project(tree.geometries[np.unique(b)])
        lookup = dict(zip(np.unique(b), local))
        by = collections.defaultdict(list)
        for i, j in zip(a, b):
            by[i].append(lookup[j])
        for i, polys in by.items():
            masks[i][source] = sh.union_all(polys) if len(polys) > 1 else polys[0]
    for p, m in zip(project(g), masks):
        allowed, details = field.permitted_footprint(p, m)
        clips = {
            s: dict(**d, accepted=field.a.m.permitted({s: d}))
            for s, d in details.items()
            if d["area_m2"]
        }
        trimmed = any(not d["accepted"] for d in clips.values())
        yield dict(clips=clips, original_m2=p.area, retained_m2=allowed.area, trimmed=trimmed), allowed


def correct(k):
    baseline = read("docs/snowrecon_b71_r12_forest.json")["towns"][k]
    out = {}
    cuts = {}
    if baseline:
        gs = whole(k)
        order = {h: i for i, h in enumerate(ids(gs)) if h in baseline}
        assert list(order) == list(baseline), k
        for h, (row, allowed) in zip(order, measure_lots(k, gs[list(order.values())])):
            out[h] = dict(
                **row,
                index=order[h],
                wasAdmitted=baseline[h].get("wasAdmitted", baseline[h]["admitted"])
            )
            if row["trimmed"]:
                cuts[order[h]] = allowed.wkb_hex
            if len(out) % 500 == 0:
                print(k, len(out), flush=True)
    write(T / ("kept" + k), cuts)
    write(T / ("permit" + k), out)
    print(k, "done", len(out), len(cuts), flush=True)


def follow(fn, prefix, ready, n):
    todo = [k for k in read(T / "towns") if not (T / (prefix + k)).exists()]
    with mp.get_context("fork").Pool(n, maxtasksperchild=1) as pool:
        jobs = []
        while todo or jobs:
            for job in jobs[:]:
                if job.ready():
                    job.get()
                    jobs.remove(job)
            for k in todo[:]:
                if ready(k):
                    jobs.append(pool.apply_async(fn, (k,)))
                    todo.remove(k)
            time.sleep(2)


def prior_lots(k):
    # The original census let narrow national/A45 overlaps through before the first replay.
    f = np.array(read(T / ("land" + k))["flags"])
    a = np.flatnonzero(f == "")
    gs = whole(k)[a]
    hits = set()
    if len(gs):
        for source, tree in layers(k[:2], sh.box(*sh.total_bounds(gs)).buffer(0.001)):
            assert tree is not None
            ix, j = tree.query(gs, predicate="intersects")
            hits.update(ix[~sh.touches(gs[ix], tree.geometries[j])].tolist())
    out = {}
    cuts = {}
    if hits:
        selected = sorted(hits)
        g = gs[selected]
        for i, h, (row, allowed) in zip(selected, ids(g), measure_lots(k, g)):
            out[h] = dict(**row, index=int(a[i]), ordinal=i, wasAdmitted=True)
            if row["trimmed"]:
                cuts[i] = allowed.wkb_hex
    print(k, len(hits), len(cuts), flush=True)
    write(T / ("saved" + k), cuts)
    write(T / ("priorLot" + k), out)


if __name__ == "__main__":
    follow(correct, "permit", lambda k: (T / ("stats" + k)).exists(), 4)

    follow(prior_lots, "priorLot", lambda k: (T / ("land" + k)).exists(), 2)
