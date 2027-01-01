"""Certify straight lift room. An unsuccessful witness search is not a rejection."""

from snowrecon_b71_r10_graph import *
from scipy.spatial.distance import cdist
import math


def chord(parts):
    g = sh.union_all(parts) if len(parts) > 1 else parts[0]
    if not g.is_valid:
        g = g.buffer(0)
    inset = g.buffer(-10)
    longest = 0.0
    for p in sh.get_parts(inset):
        if p.is_empty:
            continue
        b = sh.bounds(p)
        if np.hypot(b[2] - b[0], b[3] - b[1]) < 300:
            longest = max(longest, float(np.hypot(b[2] - b[0], b[3] - b[1])))
            continue
        a = sh.get_coordinates(p.convex_hull)[:-1]
        dist = cdist(a, a)
        i, j = np.unravel_index(dist.argmax(), dist.shape)
        span = dist[i, j]
        longest = max(longest, span)
        if span < 300:
            continue
        vec = (a[i] - a[j]) / span
        rect = sh.get_coordinates(sh.minimum_rotated_rectangle(p))
        sides = np.diff(rect, axis=0)[:2]
        u = sides[np.argmax(np.linalg.norm(sides, axis=1))]
        for v0 in (u / np.linalg.norm(u), vec):
            normal = v0[::-1] * [-1, 1]
            cross = a @ normal
            s = 0.5 * (max(cross) + min(cross))
            center = a.mean(axis=0)
            center += normal * (s - center @ normal)
            for count in (1, 7):
                off = (
                    np.array([0]) if count == 1 else np.linspace(min(cross) - s, max(cross) - s, 9)[1:-1]
                )
                base = center + off[:, None] * normal
                lines = sh.linestrings(np.stack([base - v0 * span, base + v0 * span], axis=1))
                chords = sh.get_parts(sh.intersection(p, lines))
                for q in chords[sh.length(chords) >= 300]:
                    if g.boundary.distance(q) < 9.999999:
                        continue
                    if len(parts) > 1 and max(sh.length(sh.intersection(parts, q))) < 150:
                        continue
                    return q.length, sh.get_coordinates(q)[[0, -1]].tolist()
    return longest, None


def grain(k):
    if (T / ("grain" + k)).exists():
        return
    disk()
    crs, adj, groups, stops = pickle.loads((T / ("graph" + k)).read_bytes())
    if not groups:
        write(T / ("grain" + k), [])
        return
    gs = whole(k)[np.flatnonzero(np.asarray(read(T / ("land" + k))["flags"]) == "")]
    m = core.to_metres(gs, crs)
    hs = ids(gs)
    bans, blocks = excluded()
    out = []
    proved = {}
    for group in sorted(groups, key=len):
        if tuple(sorted(hs[j] for j in group)) in blocks:
            out.append([group, "prior", None])
            continue
        inherited = next(
            (
                proved[sub]
                for size in range(1, len(group))
                for sub in itertools.combinations(group, size)
                if sub in proved
            ),
            None,
        )
        span, line = inherited or chord(m[list(group)])
        if line:
            proved[group] = (span, line)
            out.append([group, "room", line])
        else:
            out.append([group, "short" if span < 300 else "unresolved", span])
    print(k, len(out), collections.Counter(s for g, s, z in out), flush=True)
    write(T / ("grain" + k), out)


if __name__ == "__main__":
    with mp.get_context("fork").Pool(3) as pool:
        list(pool.imap_unordered(grain, sys.argv[1:]))
