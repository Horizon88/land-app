"""Process the added forest-edge combinations on cached native tiles only."""

from snowrecon_b71_r12_growth import *
from snowrecon_b71_r10_grain import chord
import time


def reopened(k):
    dest = T / ("extra" + k)
    if dest.exists():
        return
    configure()
    delta = read(T / ("delta" + k))
    groups = delta["sets"]
    if not groups:
        write(dest, [])
        return
    raw = whole(k)
    flags = read(T / ("land" + k))["flags"]
    new = [t["index"] for t in read(T / ("forest" + k)).values() if t["admitted"]]
    gs = raw[np.r_[np.flatnonzero(np.asarray(flags) == ""), new]]
    crs = read(CENSUS)["towns"][k]["crs"]
    m = core.to_metres(gs, crs)
    labels = delta["members"]
    assert all(ids([gs[int(i)]])[0] == h for i, h in labels.items())
    banned, blocks = excluded()
    records = []
    counts = collections.Counter()
    for group in groups:
        g = sh.union_all(gs[group])
        h = v.m.few.c.digest(g)
        row = dict(group=group, shape=h)
        records.append(row)
        if (
            h in banned
            or v.m.r.gid(g) in banned
            or tuple(sorted(labels[str(i)] for i in group)) in blocks
        ):
            row.update(reason="previous scope")
            continue
        span, line = chord(m[group])
        if not line:
            row.update(reason="inset span" if span < 300 else "unproved chord", span=span)
            continue
        keys = v.tilekeys(g)
        missing = [t for t in keys if not tilepath(t).is_file()]
        if missing:
            row.update(reason="native budget", missing=len(missing))
            continue
        q = dict(group=group, shape=h, k=k, keys=keys)
        with patch.object(parent, "site", lambda _: g):
            process(q)
        d = read(T / ("trial" + h))
        row.update(
            {a: d[a] for a in ("reason", "verdict", "margin", "actual", "limit", "unit") if a in d}
        )
        if d["verdict"] == "road pending":
            row["reason"] = "road pending"
            write(T / ("pending" + h), q)
        row["keys"] = keys
        counts[d["verdict"]] += 1
    write(dest, records)
    print(k, len(records), counts, flush=True)


if __name__ == "__main__":
    todo = priority()
    with mp.get_context("fork").Pool(2, maxtasksperchild=1) as pool:
        tasks = []
        while todo:
            for k in todo[:]:
                if (T / ("delta" + k)).exists():
                    tasks.append(pool.apply_async(reopened, (k,)))
                    todo.remove(k)
            if todo:
                time.sleep(5)
        for t in tasks:
            t.get()
