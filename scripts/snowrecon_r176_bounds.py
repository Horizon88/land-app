"""DEM-independent upper bounds on unresolved sets using every permitted part.
Keep even the entire union for rejection. No unassigned area earns a pass.
"""

from snowrecon_r176_gap import *


def bound(j):
    try:
        return f.screen(j)
    except ValueError as e:
        if "zero-size array" not in str(e):
            raise
        inner = f.shape(j).buffer(-10)
        span = max(
            (
                pdist(sh.get_coordinates(g.convex_hull)).max(initial=0)
                for g in sh.get_parts(inner)
            ),
            default=0,
        )
        return ("inset" if span < 300 else "fit", float(span))


def batch(ix):
    return [(int(j), *bound(j)) for j in ix]


if __name__ == "__main__":
    q, p, a, state, jobs = setup_gap()
    todo = np.flatnonzero(state == 4)
    result = {}
    with mp.get_context("fork").Pool(4) as pool:
        for rows in pool.imap(
            batch, [todo[i : i + 250] for i in range(0, len(todo), 250)]
        ):
            result.update({j: (s, x) for j, s, x in rows})
            if len(result) % 10000 == 0:
                print(len(result), Counter(s for s, x in result.values()), flush=True)
    save("geometry", result)
    print(Counter(s for s, x in result.values()))
