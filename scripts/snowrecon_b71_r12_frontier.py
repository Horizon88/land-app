"""Revisit lane 10 unproved spans and gaps. Never infer relief from missing pixels."""

from snowrecon_b71_r12_resume import priority
from snowrecon_b71_r12_native import *
from snowrecon_b71_r10_grain import cdist
import subprocess


def extra(parts):
    # Try the furthest convex-hull endpoints and chords through them.
    # A failed witness is still unresolved, never an upper bound.
    u = sh.union_all(parts)
    longest = 0.0
    for p in sh.get_parts(u.buffer(-10)):
        if p.is_empty:
            continue
        a = sh.get_coordinates(p.convex_hull)[:-1]
        d = cdist(a, a)
        longest = max(longest, float(d.max()))
        if d.max() < 300:
            continue
        i, j = np.where(np.triu(d >= 300))
        near = np.argsort(d[i, j])[-16:]
        lines = sh.linestrings(np.stack([a[i[near]], a[j[near]]], axis=1))
        bits = sh.get_parts(sh.intersection(lines, p))
        for q in bits[sh.length(bits) >= 300]:
            if q.distance(u.boundary) >= 9.999999 and max(sh.length(sh.intersection(parts, q))) >= 150:
                return q.length, True
    return longest, False


def pending(k):
    c = read(CENSUS)["towns"][k]
    rows = read(T / ("grain" + k))
    assert fingerprint(rows) == c["grain"]
    cells = c["lowCells"]
    missing = [
        (group, why)
        for group, why, _ in rows
        if why == "unresolved" or why == "room" and any(str(i) not in cells for i in group)
    ]
    assert len(missing) == c["proofs"].get("coarse gap", 0) + c["geometry"].get("unresolved", 0)

    def height(item):
        a = [cells.get(str(i)) for i in item[0]]
        return max(t[1] for t in a) - min(t[0] for t in a) if all(a) else -1

    # Honshu has no view score. Unknown bounds follow measured ones.
    return sorted(missing, key=lambda a: (-height(a), len(a[0]), a[0]))


def prepare_queue(k):
    if (T / ("resume" + k)).exists():
        return
    configure()
    rows = pending(k)
    gs = lots(k)
    m = core.to_metres(gs, read(CENSUS)["towns"][k]["crs"])
    hashes = ids(gs)
    banned, blocks = excluded()
    probes = {}
    for i in {i for a, _ in rows for i in a}:
        pt = gs[i].representative_point()
        x, y = map(int, core.tile_xy(pt.y, pt.x, 17))
        probes[i] = f"17/{x}/{y}"
    exists = {key: tilepath(key).exists() for key in set(probes.values())}
    keys = set(read(T / "keys17") if (T / "keys17").exists() else [])
    needed = {}
    queue = []
    counts = collections.Counter()
    for group, why in rows:
        if why == "unresolved":
            span, found = extra(m[group])
            if not found:
                counts["unproved chord" if span >= 300 else "inset short"] += 1
                continue
        if len(keys) >= 1500 and any(not exists[probes[i]] and probes[i] not in keys for i in group):
            counts["missing native coverage"] += 1
            continue
        g = sh.union_all(gs[group])
        h = v.m.few.c.digest(g)
        if h in banned or v.m.r.gid(g) in banned or tuple(sorted(hashes[j] for j in group)) in blocks:
            counts["prior shape"] += 1
            continue
        kk = v.tilekeys(g)
        missing = [key for key in kk if key not in keys and not tilepath(key).exists()]
        if len(keys) + len(missing) > 1500:
            counts["missing native coverage"] += 1
            continue
        for key in missing:
            needed[key] = True
            keys.add(key)
        queue.append(dict(k=k, shape=h, keys=kk, group=group, source=why))
    print(k, len(rows), counts, len(queue), len(needed), flush=True)
    if needed:
        acquire(list(needed))
    write(T / ("resume" + k), dict(remaining=counts, queue=queue, total=len(rows)))


if __name__ == "__main__":
    for k in sys.argv[1:] or priority():
        prepare_queue(k)
